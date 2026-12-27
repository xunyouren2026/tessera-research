# -*- coding: utf-8 -*-
"""步骤 044/100 · baseline_implementation（基线实现）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 实现基线系统/基线方法
    输入  : 028 条件矩阵（本实现以 044_input.json 的带标签样本集 + 参数为主输入）
    输出  : 基线代码 + 运行说明
    产物  : outputs/044_baseline/（目录型产物）
    验收  : 基线独立成仓/目录；可一键运行；与改进实现无共享代码

本模块做的是一件真实、有限、可验证的软件工作：把"一个确定性、可复算、
可一键重跑的基线算法"落成**一个独立目录**，并把"独立性 / 确定性 / 逐条预测"
变成可程序化复核的结构化记录。

它明确不做、也绝不伪装做的事：
    * 不代写科研结论，不声称该基线比任何改进方法更好；本模块只实现、
      登记、复算、渲染，基线在输入数据上的表现由真实计算得出后照实写入产物。
    * 不把"代码文本写进目录"冒充"程序真的运行过"：本步骤通过 subprocess
      真实执行目录内的独立入口脚本 baseline_cli.py，由其产出逐条预测文件，
      再对产物做字节级与哈希级复核。
    * 不与步骤 046 改进实现共享任何代码：目录内含独立入口脚本、独立参数、
      独立样本快照、独立输出；本步骤对文件哈希与模块依赖做静态校验，
      若 046 产物存在则断言哈希集合不重叠，若缺失则如实记录"未检出"，
      绝不伪造一个改进实现来"通过"校验。
    * 不用时间戳污染可复现产物：044_baseline/ 目录内所有文件均为确定性内容，
      两次独立运行产出的 predictions.json 必须字节一致（SHA-256 相同）。
    * 缺输入即阻塞：真实模式输入来自 inputs/，自检模式来自 selftest_inputs/，
      缺文件由框架抛 EvidenceError，绝不兜底造假数据。
    * 自检合成材料只放 selftest_inputs/044_input.json，且带 synthetic 标记；
      不把合成数据写进代码分支当结果。

基线算法（真实实现，含两个阶段）：
    阶段一 FIT：对带标签文本样本做确定性分层划分（固定种子），构建排序词表，
      统计各类别词频与文档数，用拉普拉斯平滑计算 log 先验与 log 条件概率
      （多项式朴素贝叶斯 / 词频模型）。
    阶段二 PREDICT：对每条样本按 log 打分，取最大得分类别（确定性平局规则），
      用 softmax 输出置信分数与间隔，逐条记录 id / 期望 / 预测 / 是否正确 /
      分数 / 间隔 / 各类 log 分数 / 使用的词表项 / 所属划分。

模块自包含：除执行框架 research_agent.core / io / spec 外只用标准库；
所有分词、拟合、打分、哈希、渲染、自测均在本文件内真实实现。
独立目录 044_baseline/ 内的 baseline_cli.py 是一份**独立、标准库、可单命令
重跑**的业务产物（基线程序本身），不是批量生成步骤代码的脚本。

复现命令：
    python 044_baseline_implementation/s044_baseline_implementation.py --self-test
    python 044_baseline_implementation/s044_baseline_implementation.py --selftest
    python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py
    python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py --verify
"""
from __future__ import annotations

import argparse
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
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（044_baseline_implementation/），不是 Python 包。
# 加入项目根，使 `python 044_baseline_implementation/s044_*.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量、编译期正则、方法学默认参数
#    方法学参数可被 ctx.config_value("baseline_<key>", default) 覆盖。
# ---------------------------------------------------------------------------

STEP_NUM = 44
SLUG = "baseline_implementation"

# 主产物（目录型）：写到 self.store 内的 044_baseline/ 子目录。
ARTIFACT_DIR = "044_baseline"
PROGRAM_NAME = "baseline_cli.py"
SAMPLES_NAME = "samples.json"
PARAMS_NAME = "params.json"
MODEL_NAME = "model.json"
PREDICTIONS_JSON = "predictions.json"
PREDICTIONS_CSV = "predictions.csv"
PREDICTIONS_JSONL = "predictions.jsonl"
PREDICTIONS_MD = "predictions.md"
FINGERPRINT_NAME = "version_fingerprint.json"
INDEX_NAME = "_index.json"
README_NAME = "README.md"

# 步骤级辅助产物（写在 outputs/ 顶层，不在目录型主产物内）。
ARTIFACT_REPORT = "044_report.md"
ARTIFACT_SELFTEST = "044_self_test.json"
ARTIFACT_VERIFICATION = "044_verification.json"
ARTIFACT_INDEPENDENCE = "044_independence.json"
ARTIFACT_DETERMINISM = "044_determinism.json"

INPUT_NAME = "044_input"
UPSTREAM_CONDITION_MATRIX_NUM = 28
IMPROVED_STEP_NUM = 46

MODEL_ALGORITHM = "multinomial_naive_bayes_wordfreq"
MODEL_VERSION = "1.0.0"

DEFAULT_SEED = 4417
DEFAULT_SMOOTHING_ALPHA = 1.0
DEFAULT_MIN_TOKEN_LEN = 2
DEFAULT_TRAIN_FRACTION = 0.7
DEFAULT_MAX_FEATURES = 0
DEFAULT_LOWERCASE = True
DEFAULT_REMOVE_STOPWORDS = True
DEFAULT_TIE_BREAK = "lexicographic"

# 可作为方法学参数登记/覆盖的键集合；防止输入塞入无关字段参与计算。
ALLOWED_PARAM_KEYS = frozenset({
    "seed", "smoothing_alpha", "lowercase", "remove_stopwords",
    "min_token_len", "train_fraction", "max_features", "tie_break",
})
ALLOWED_TIE_BREAKS = frozenset({"lexicographic", "prior"})

# 独立入口脚本允许依赖的顶层模块白名单（纯标准库）。
STDLIB_MODULES = frozenset({
    "argparse", "csv", "hashlib", "io", "json", "math", "os", "random",
    "re", "sys", "unicodedata", "pathlib", "collections", "typing",
    "dataclasses", "subprocess", "tempfile", "shutil", "functools",
    "itertools", "statistics", "textwrap", "__future__",
})

# 与改进实现"无共享代码"的静态判定：独立入口脚本正文不得引用这些标记。
NON_SHARED_MODULE_MARKERS = ("046", "improved_implementation", "research_agent")

# 停用词表。步骤模块与目录内独立程序使用同一份表，保证分词口径一致。
STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "is", "in", "with", "this", "that",
    "to", "for", "on", "as", "it", "be", "are", "by", "from", "at",
    "or", "we", "our", "its",
})

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
IMPORT_RE = re.compile(
    r"^\s*(?:from\s+([A-Za-z_][A-Za-z0-9_]*)|"
    r"import\s+([A-Za-z_][A-Za-z0-9_]*))", re.M)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

DEFAULT_PARAMS: dict[str, Any] = {
    "seed": DEFAULT_SEED,
    "smoothing_alpha": DEFAULT_SMOOTHING_ALPHA,
    "lowercase": DEFAULT_LOWERCASE,
    "remove_stopwords": DEFAULT_REMOVE_STOPWORDS,
    "min_token_len": DEFAULT_MIN_TOKEN_LEN,
    "train_fraction": DEFAULT_TRAIN_FRACTION,
    "max_features": DEFAULT_MAX_FEATURES,
    "tie_break": DEFAULT_TIE_BREAK,
}


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class BaselineInputError(ValueError):
    """044_input 材料不符合 schema（缺字段/标签非法/样本重复等）。"""


class BaselineParamError(ValueError):
    """基线参数越界或类型不合规。"""


class BaselineModelError(ValueError):
    """拟合/打分阶段发现模型结构不自洽（程序错误或数据退化）。"""


class BaselineRunError(RuntimeError):
    """独立入口脚本执行失败或产出缺失。"""


class IndependenceError(RuntimeError):
    """独立性静态校验本身无法完成（目录不可读等）。"""


class DeterminismError(RuntimeError):
    """确定性复跑校验未得到可比对的两份字节。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class Sample:
    """一条带标签的文本样本。id 是稳定的输入标识。"""

    id: str
    text: str
    label: str

    def to_dict(self) -> dict[str, Any]:
        out = {"id": self.id, "text": self.text, "label": self.label}
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Sample":
        return cls(
            id=str(payload.get("id", "")),
            text=str(payload.get("text", "")),
            label=str(payload.get("label", "")),
        )

    @property
    def is_usable(self) -> bool:
        return bool(self.id.strip()) and bool(self.text.strip()) and bool(self.label)


@dataclass
class BaselineParams:
    """基线算法的可登记参数；validate() 做边界校验。"""

    seed: int = DEFAULT_SEED
    smoothing_alpha: float = DEFAULT_SMOOTHING_ALPHA
    lowercase: bool = DEFAULT_LOWERCASE
    remove_stopwords: bool = DEFAULT_REMOVE_STOPWORDS
    min_token_len: int = DEFAULT_MIN_TOKEN_LEN
    train_fraction: float = DEFAULT_TRAIN_FRACTION
    max_features: int = DEFAULT_MAX_FEATURES
    tie_break: str = DEFAULT_TIE_BREAK

    def to_dict(self) -> dict[str, Any]:
        out = {
            "seed": int(self.seed),
            "smoothing_alpha": float(self.smoothing_alpha),
            "lowercase": bool(self.lowercase),
            "remove_stopwords": bool(self.remove_stopwords),
            "min_token_len": int(self.min_token_len),
            "train_fraction": float(self.train_fraction),
            "max_features": int(self.max_features),
            "tie_break": str(self.tie_break),
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BaselineParams":
        return cls(
            seed=int(payload.get("seed", DEFAULT_SEED)),
            smoothing_alpha=float(payload.get("smoothing_alpha",
                                             DEFAULT_SMOOTHING_ALPHA)),
            lowercase=bool(payload.get("lowercase", DEFAULT_LOWERCASE)),
            remove_stopwords=bool(payload.get("remove_stopwords",
                                             DEFAULT_REMOVE_STOPWORDS)),
            min_token_len=int(payload.get("min_token_len",
                                         DEFAULT_MIN_TOKEN_LEN)),
            train_fraction=float(payload.get("train_fraction",
                                            DEFAULT_TRAIN_FRACTION)),
            max_features=int(payload.get("max_features",
                                        DEFAULT_MAX_FEATURES)),
            tie_break=str(payload.get("tie_break", DEFAULT_TIE_BREAK)),
        )

    def validate(self) -> None:
        if int(self.seed) < 0:
            raise BaselineParamError("seed 必须是非负整数")
        if not (float(self.smoothing_alpha) > 0.0):
            raise BaselineParamError("smoothing_alpha 必须大于 0")
        if int(self.min_token_len) < 1:
            raise BaselineParamError("min_token_len 必须 >= 1")
        if not (0.0 < float(self.train_fraction) <= 1.0):
            raise BaselineParamError("train_fraction 必须在 (0, 1] 区间")
        if int(self.max_features) < 0:
            raise BaselineParamError("max_features 必须 >= 0")
        if str(self.tie_break) not in ALLOWED_TIE_BREAKS:
            raise BaselineParamError("tie_break 取值不在允许集合内")


@dataclass
class FittedModel:
    """阶段一（FIT）的产物：词表、log 先验、log 条件概率及计数。"""

    algorithm: str = MODEL_ALGORITHM
    version: str = MODEL_VERSION
    seed: int = DEFAULT_SEED
    labels: list[str] = field(default_factory=list)
    vocab: list[str] = field(default_factory=list)
    log_prior: dict[str, float] = field(default_factory=dict)
    log_prob: dict[str, dict[str, float]] = field(default_factory=dict)
    class_doc_count: dict[str, int] = field(default_factory=dict)
    class_token_total: dict[str, int] = field(default_factory=dict)
    n_train: int = 0
    n_test: int = 0
    train_ids: list[str] = field(default_factory=list)
    test_ids: list[str] = field(default_factory=list)
    smoothing_alpha: float = DEFAULT_SMOOTHING_ALPHA
    vocab_size: int = 0

    def to_dict(self) -> dict[str, Any]:
        out = {
            "algorithm": self.algorithm,
            "version": self.version,
            "seed": int(self.seed),
            "labels": list(self.labels),
            "vocab": list(self.vocab),
            "log_prior": {k: float(v) for k, v in self.log_prior.items()},
            "log_prob": {
                c: {t: float(v) for t, v in row.items()}
                for c, row in self.log_prob.items()
            },
            "class_doc_count": {k: int(v) for k, v in self.class_doc_count.items()},
            "class_token_total": {k: int(v) for k, v in self.class_token_total.items()},
            "n_train": int(self.n_train),
            "n_test": int(self.n_test),
            "train_ids": list(self.train_ids),
            "test_ids": list(self.test_ids),
            "smoothing_alpha": float(self.smoothing_alpha),
            "vocab_size": int(self.vocab_size),
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FittedModel":
        raw_log_prob = payload.get("log_prob", {})
        log_prob = {
            str(c): {str(t): float(v) for t, v in dict(row).items()}
            for c, row in dict(raw_log_prob).items()
        }
        return cls(
            algorithm=str(payload.get("algorithm", MODEL_ALGORITHM)),
            version=str(payload.get("version", MODEL_VERSION)),
            seed=int(payload.get("seed", DEFAULT_SEED)),
            labels=[str(x) for x in payload.get("labels", [])],
            vocab=[str(x) for x in payload.get("vocab", [])],
            log_prior={str(k): float(v)
                       for k, v in dict(payload.get("log_prior", {})).items()},
            log_prob=log_prob,
            class_doc_count={str(k): int(v)
                             for k, v in dict(payload.get("class_doc_count", {})).items()},
            class_token_total={str(k): int(v)
                               for k, v in dict(payload.get("class_token_total", {})).items()},
            n_train=int(payload.get("n_train", 0)),
            n_test=int(payload.get("n_test", 0)),
            train_ids=[str(x) for x in payload.get("train_ids", [])],
            test_ids=[str(x) for x in payload.get("test_ids", [])],
            smoothing_alpha=float(payload.get("smoothing_alpha",
                                             DEFAULT_SMOOTHING_ALPHA)),
            vocab_size=int(payload.get("vocab_size", 0)),
        )

    @property
    def is_consistent(self) -> bool:
        if not self.labels or not self.vocab:
            return False
        if set(self.log_prior) != set(self.labels):
            return False
        for label in self.labels:
            row = self.log_prob.get(label, {})
            if set(row) != set(self.vocab):
                return False
        return self.vocab == sorted(self.vocab) and self.vocab_size == len(self.vocab)


@dataclass
class PredictionRecord:
    """阶段二（PREDICT）的逐条记录。"""

    sample_id: str = ""
    expected: str = ""
    predicted: str = ""
    correct: bool = False
    score: float = 0.0
    margin: float = 0.0
    log_scores: dict[str, float] = field(default_factory=dict)
    tokens: list[str] = field(default_factory=list)
    split: str = "test"

    def to_dict(self) -> dict[str, Any]:
        out = {
            "id": self.sample_id,
            "expected": self.expected,
            "predicted": self.predicted,
            "correct": bool(self.correct),
            "score": float(self.score),
            "margin": float(self.margin),
            "log_scores": {k: float(v) for k, v in self.log_scores.items()},
            "tokens": list(self.tokens),
            "split": self.split,
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PredictionRecord":
        return cls(
            sample_id=str(payload.get("id", "")),
            expected=str(payload.get("expected", "")),
            predicted=str(payload.get("predicted", "")),
            correct=bool(payload.get("correct", False)),
            score=float(payload.get("score", 0.0)),
            margin=float(payload.get("margin", 0.0)),
            log_scores={str(k): float(v)
                        for k, v in dict(payload.get("log_scores", {})).items()},
            tokens=[str(x) for x in payload.get("tokens", [])],
            split=str(payload.get("split", "test")),
        )

    @property
    def fields_complete(self) -> bool:
        required = ("id", "expected", "predicted", "correct", "score",
                    "margin", "log_scores", "tokens", "split")
        payload = self.to_dict()
        return all(key in payload for key in required) and bool(self.sample_id)


@dataclass
class BaselineResult:
    """一次完整基线运行（拟合 + 全量逐条预测）的内存结果。"""

    algorithm: str = MODEL_ALGORITHM
    version: str = MODEL_VERSION
    seed: int = DEFAULT_SEED
    params: dict[str, Any] = field(default_factory=dict)
    model: FittedModel = field(default_factory=FittedModel)
    summary: dict[str, Any] = field(default_factory=dict)
    records: list[PredictionRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        out = {
            "algorithm": self.algorithm,
            "version": self.version,
            "seed": int(self.seed),
            "params": dict(self.params),
            "model": self.model.to_dict(),
            "summary": dict(self.summary),
            "records": [rec.to_dict() for rec in self.records],
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BaselineResult":
        return cls(
            algorithm=str(payload.get("algorithm", MODEL_ALGORITHM)),
            version=str(payload.get("version", MODEL_VERSION)),
            seed=int(payload.get("seed", DEFAULT_SEED)),
            params=dict(payload.get("params", {})),
            model=FittedModel.from_dict(payload.get("model", {})),
            summary=dict(payload.get("summary", {})),
            records=[PredictionRecord.from_dict(r)
                     for r in payload.get("records", [])],
        )

    @property
    def n_records(self) -> int:
        return len(self.records)


@dataclass
class IndependenceReport:
    """与步骤 046 改进实现"无共享代码"的静态校验报告。"""

    baseline_dir: str = ""
    improved_dir: str = ""
    improved_exists: bool = False
    baseline_file_count: int = 0
    improved_file_count: int = 0
    baseline_hashes: list[str] = field(default_factory=list)
    improved_hashes: list[str] = field(default_factory=list)
    shared_hashes: list[str] = field(default_factory=list)
    module_imports: list[str] = field(default_factory=list)
    non_stdlib_imports: list[str] = field(default_factory=list)
    forbidden_references: list[str] = field(default_factory=list)
    status: str = "not_checked"

    def to_dict(self) -> dict[str, Any]:
        out = {
            "baseline_dir": self.baseline_dir,
            "improved_dir": self.improved_dir,
            "improved_exists": bool(self.improved_exists),
            "baseline_file_count": int(self.baseline_file_count),
            "improved_file_count": int(self.improved_file_count),
            "baseline_hashes": list(self.baseline_hashes),
            "improved_hashes": list(self.improved_hashes),
            "shared_hashes": list(self.shared_hashes),
            "module_imports": list(self.module_imports),
            "non_stdlib_imports": list(self.non_stdlib_imports),
            "forbidden_references": list(self.forbidden_references),
            "status": self.status,
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IndependenceReport":
        return cls(
            baseline_dir=str(payload.get("baseline_dir", "")),
            improved_dir=str(payload.get("improved_dir", "")),
            improved_exists=bool(payload.get("improved_exists", False)),
            baseline_file_count=int(payload.get("baseline_file_count", 0)),
            improved_file_count=int(payload.get("improved_file_count", 0)),
            baseline_hashes=[str(x) for x in payload.get("baseline_hashes", [])],
            improved_hashes=[str(x) for x in payload.get("improved_hashes", [])],
            shared_hashes=[str(x) for x in payload.get("shared_hashes", [])],
            module_imports=[str(x) for x in payload.get("module_imports", [])],
            non_stdlib_imports=[str(x) for x in payload.get("non_stdlib_imports", [])],
            forbidden_references=[str(x) for x in payload.get("forbidden_references", [])],
            status=str(payload.get("status", "not_checked")),
        )

    @property
    def independent(self) -> bool:
        """046 缺失时如实记录未检出（不视为共享代码失败）；存在则要求零重叠。"""
        clean_modules = (not self.non_stdlib_imports
                         and not self.forbidden_references)
        if not clean_modules:
            return False
        if not self.improved_exists:
            return True
        return not self.shared_hashes


@dataclass
class DeterminismReport:
    """确定性复跑字节一致校验报告。"""

    command: str = ""
    run1_sha256: str = ""
    run2_sha256: str = ""
    byte_identical: bool = False
    verify_returncode: int = -1
    verify_reported_sha256: str = ""
    n_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        out = {
            "command": self.command,
            "run1_sha256": self.run1_sha256,
            "run2_sha256": self.run2_sha256,
            "byte_identical": bool(self.byte_identical),
            "verify_returncode": int(self.verify_returncode),
            "verify_reported_sha256": self.verify_reported_sha256,
            "n_bytes": int(self.n_bytes),
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeterminismReport":
        return cls(
            command=str(payload.get("command", "")),
            run1_sha256=str(payload.get("run1_sha256", "")),
            run2_sha256=str(payload.get("run2_sha256", "")),
            byte_identical=bool(payload.get("byte_identical", False)),
            verify_returncode=int(payload.get("verify_returncode", -1)),
            verify_reported_sha256=str(payload.get("verify_reported_sha256", "")),
            n_bytes=int(payload.get("n_bytes", 0)),
        )

    @property
    def passed(self) -> bool:
        return (self.byte_identical
                and self.run1_sha256 == self.run2_sha256
                and self.verify_returncode == 0
                and self.verify_reported_sha256 == self.run1_sha256)


@dataclass
class BaselineInput:
    """044_input.json 的结构化装载结果。"""

    samples: list[Sample] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    params: BaselineParams = field(default_factory=BaselineParams)
    data_origin: str = "RESEARCHER_INPUT"
    notice: str = ""
    label_noise_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        out = {
            "samples": [s.to_dict() for s in self.samples],
            "labels": list(self.labels),
            "params": self.params.to_dict(),
            "data_origin": self.data_origin,
            "notice": self.notice,
            "label_noise_note": self.label_noise_note,
        }
        return out

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BaselineInput":
        return cls(
            samples=[Sample.from_dict(s) for s in payload.get("samples", [])],
            labels=[str(x) for x in payload.get("labels", [])],
            params=BaselineParams.from_dict(payload.get("params", {})),
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
            notice=str(payload.get("notice", "")),
            label_noise_note=str(payload.get("label_noise_note", "")),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法函数（文本规范化、解析、数值内核全部本文件内实现）
# ---------------------------------------------------------------------------


def normalize_text(text: str, lowercase: bool) -> str:
    """Unicode NFKC 规范化 + 可选小写，不做任何语义改写。"""
    value = unicodedata.normalize("NFKC", str(text))
    if lowercase:
        value = value.lower()
    return value


def tokenize(text: str, params: BaselineParams) -> list[str]:
    """按词边界切分，过滤短词与停用词；返回稳定的词序列。"""
    value = normalize_text(text, bool(params.lowercase))
    words = WORD_RE.findall(value)
    min_len = int(params.min_token_len)
    drop = bool(params.remove_stopwords)
    out: list[str] = []
    for word in words:
        if len(word) < min_len:
            continue
        if drop and word in STOPWORDS:
            continue
        out.append(word)
    return out


def token_counts(tokens: Sequence[str]) -> dict[str, int]:
    """统计词频；键为词，值为出现次数。"""
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def levenshtein(a: str, b: str) -> int:
    """经典编辑距离 DP；用于自测的已知参考值校验。"""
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


def jaccard(a_tokens: Sequence[str], b_tokens: Sequence[str]) -> float:
    """集合 Jaccard 相似度。"""
    set_a = set(a_tokens)
    set_b = set(b_tokens)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def cosine_similarity(counts_a: Mapping[str, float],
                      counts_b: Mapping[str, float]) -> float:
    """基于词频字典的余弦相似度。"""
    keys = set(counts_a) | set(counts_b)
    if not keys:
        return 0.0
    dot = sum(float(counts_a.get(k, 0.0)) * float(counts_b.get(k, 0.0))
              for k in keys)
    norm_a = math.sqrt(sum(float(v) ** 2 for v in counts_a.values()))
    norm_b = math.sqrt(sum(float(v) ** 2 for v in counts_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def erf(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 近似；本文件内实现的小型数值内核。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t
              - 0.284496736) * t + 0.254829592) * t)
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态 CDF：0.5*(1+erf(x/sqrt(2)))。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def chi2_sf_1df(x: float) -> float:
    """自由度 1 的卡方上尾概率：2*(1-Phi(sqrt(x)))。"""
    if x <= 0:
        return 1.0
    return 2.0 * (1.0 - normal_cdf(math.sqrt(float(x))))


def sha256_hex(text: str) -> str:
    """对 UTF-8 文本求 SHA-256 十六进制串。"""
    return io.sha256_bytes(text.encode("utf-8"))


def deterministic_split(samples: Sequence[Sample],
                        params: BaselineParams
                        ) -> tuple[list[str], list[str], dict[str, str]]:
    """固定种子的分层划分：每个类别内部按种子洗牌后取前 floor(n*frac) 训练。

    返回 (train_ids, test_ids, split_map)。类别按字典序遍历，保证在相同输入
    与相同种子下，任何一次调用都得到完全一致的划分。
    """
    rng = random.Random(int(params.seed))
    by_label: dict[str, list[str]] = {}
    for sample in samples:
        by_label.setdefault(sample.label, []).append(sample.id)
    train_ids: list[str] = []
    test_ids: list[str] = []
    split_map: dict[str, str] = {}
    frac = float(params.train_fraction)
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


def build_vocabulary(train_samples: Sequence[Sample],
                     params: BaselineParams) -> list[str]:
    """构建排序词表；max_features>0 时按 (总频次降序, 词字典序) 截断。"""
    freq: dict[str, int] = {}
    for sample in train_samples:
        for token in tokenize(sample.text, params):
            freq[token] = freq.get(token, 0) + 1
    vocab = sorted(freq)
    limit = int(params.max_features)
    if 0 < limit < len(vocab):
        ranked = sorted(vocab, key=lambda t: (-freq[t], t))
        vocab = sorted(ranked[:limit])
    return vocab


def fit_model(train_samples: Sequence[Sample], labels: Sequence[str],
              params: BaselineParams) -> FittedModel:
    """阶段一 FIT：统计词频、文档数，计算平滑 log 先验与 log 条件概率。"""
    alpha = float(params.smoothing_alpha)
    label_list = [str(x) for x in labels]
    vocab = build_vocabulary(train_samples, params)
    vset = set(vocab)
    class_doc_count = {c: 0 for c in label_list}
    class_token_total = {c: 0 for c in label_list}
    token_count = {c: {t: 0 for t in vocab} for c in label_list}
    for sample in train_samples:
        label = sample.label
        if label not in class_doc_count:
            raise BaselineModelError("训练样本标签不在允许类别集合内")
        toks = [t for t in tokenize(sample.text, params) if t in vset]
        class_doc_count[label] += 1
        class_token_total[label] += len(toks)
        for token, count in token_counts(toks).items():
            token_count[label][token] += count
    n_train = len(train_samples)
    n_labels = len(label_list)
    v_size = len(vocab)
    if n_train == 0 or n_labels == 0 or v_size == 0:
        raise BaselineModelError("训练集为空或词表为空，无法拟合")
    log_prior: dict[str, float] = {}
    log_prob: dict[str, dict[str, float]] = {}
    for label in label_list:
        log_prior[label] = math.log(
            (class_doc_count[label] + alpha) / (n_train + alpha * n_labels))
        denom = class_token_total[label] + alpha * v_size
        row: dict[str, float] = {}
        for token in vocab:
            row[token] = math.log((token_count[label][token] + alpha) / denom)
        log_prob[label] = row
    return FittedModel(
        algorithm=MODEL_ALGORITHM,
        version=MODEL_VERSION,
        seed=int(params.seed),
        labels=label_list,
        vocab=vocab,
        log_prior=log_prior,
        log_prob=log_prob,
        class_doc_count=class_doc_count,
        class_token_total=class_token_total,
        n_train=n_train,
        n_test=0,
        train_ids=[],
        test_ids=[],
        smoothing_alpha=alpha,
        vocab_size=v_size,
    )


def score_tokens(model: FittedModel, tokens: Sequence[str], label: str) -> float:
    """对单条样本、单个类别计算 log 打分：log 先验 + 词频*log 条件概率。"""
    value = float(model.log_prior[label])
    row = model.log_prob[label]
    for token, count in sorted(token_counts(tokens).items()):
        if token in row:
            value += count * row[token]
    return value


def softmax(log_scores: Mapping[str, float]) -> dict[str, float]:
    """把各类 log 分数归一化为概率（数值稳定版）。"""
    maximum = max(log_scores.values())
    exps: dict[str, float] = {}
    for key in sorted(log_scores):
        exps[key] = math.exp(log_scores[key] - maximum)
    total = sum(exps.values())
    probs: dict[str, float] = {}
    for key in sorted(exps):
        probs[key] = exps[key] / total
    return probs


def predict_tokens(model: FittedModel, tokens: Sequence[str],
                   tie_break: str = DEFAULT_TIE_BREAK
                   ) -> tuple[str, float, float, dict[str, float]]:
    """阶段二 PREDICT：返回 (预测类别, 置信分数, 间隔, 各类 log 分数)。

    平局规则：lexicographic 取字典序最小类别；prior 取 log 先验较大类别。
    分数/间隔/log 分数统一 round 到 9 位，保证字节级确定性。
    """
    labels = sorted(model.labels)
    log_scores = {c: score_tokens(model, tokens, c) for c in labels}
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model.log_prior[c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = softmax(log_scores)
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def confusion_matrix(records: Sequence[PredictionRecord],
                     labels: Sequence[str]) -> dict[str, dict[str, int]]:
    """混淆矩阵：{真实类别: {预测类别: 计数}}。"""
    label_list = [str(x) for x in labels]
    matrix = {t: {p: 0 for p in label_list} for t in label_list}
    for rec in records:
        if rec.expected in matrix and rec.predicted in matrix[rec.expected]:
            matrix[rec.expected][rec.predicted] += 1
    return matrix


def summarize(records: Sequence[PredictionRecord]) -> dict[str, Any]:
    """汇总逐条预测的确定性与命中情况；不产生任何结论性文字。"""
    n_total = len(records)
    n_correct = sum(1 for rec in records if rec.correct)
    out = {
        "n_samples": n_total,
        "n_correct": n_correct,
        "correct_rate": round(n_correct / n_total, 9) if n_total else 0.0,
    }
    return out


def run_pipeline(samples: Sequence[Sample], labels: Sequence[str],
                 params: BaselineParams) -> BaselineResult:
    """把 044 的科研职责变成可复算计算：分层划分 → FIT → 全量 PREDICT。"""
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if s.id in train_set]
    model = fit_model(train_samples, labels, params)
    model.n_test = len(test_ids)
    model.train_ids = sorted(train_ids)
    model.test_ids = sorted(test_ids)
    records: list[PredictionRecord] = []
    for sample in samples:
        toks = tokenize(sample.text, params)
        predicted, score, margin, log_scores = predict_tokens(
            model, toks, params.tie_break)
        records.append(PredictionRecord(
            sample_id=sample.id,
            expected=sample.label,
            predicted=predicted,
            correct=(predicted == sample.label),
            score=score,
            margin=margin,
            log_scores=log_scores,
            tokens=list(toks),
            split=split_map.get(sample.id, "test"),
        ))
    return BaselineResult(
        algorithm=MODEL_ALGORITHM,
        version=MODEL_VERSION,
        seed=int(params.seed),
        params=params.to_dict(),
        model=model,
        summary=summarize(records),
        records=records,
    )


def serialize_result(result: BaselineResult) -> bytes:
    """确定性序列化：固定排序键、固定缩进、无时间戳，供字节一致性校验。"""
    text = json.dumps(result.to_dict(), ensure_ascii=False,
                      sort_keys=True, indent=2) + "\n"
    return text.encode("utf-8")


def recompute_prediction(model_payload: Mapping[str, Any],
                         tokens: Sequence[str],
                         tie_break: str
                         ) -> tuple[str, float, float, dict[str, float]]:
    """独立复算：从 model.json + 该记录使用的 tokens 重新打分，不信任 predictions.json。

    这是验收阶段"基于真实产物内容复核"的核心：只读取落盘的拟合参数，
    用本文件的打分内核重新推导预测，用于逐条比对目录内程序的输出。
    """
    model = FittedModel.from_dict(model_payload)
    return predict_tokens(model, tokens, tie_break)


def scan_module_imports(py_text: str) -> list[str]:
    """提取 Python 源码中被 import 的顶层模块名（去重、排序）。"""
    found: list[str] = []
    for match in IMPORT_RE.finditer(py_text):
        name = match.group(1) or match.group(2)
        if name and name not in found:
            found.append(name)
    return sorted(found)


def scan_forbidden_references(py_text: str) -> list[str]:
    """检测独立入口脚本是否引用了改进实现或框架的标记（应为空）。"""
    hits: list[str] = []
    for marker in NON_SHARED_MODULE_MARKERS:
        if marker in py_text:
            hits.append(marker)
    return hits


def improved_artifact_dir() -> Path:
    """由 spec 精确推导步骤 046 改进实现的产物目录路径（不硬编码路径）。"""
    spec = spec_of(IMPROVED_STEP_NUM)
    return spec.outputs_dir / spec.artifact_rel


def collect_file_hashes(dir_path: Path) -> dict[str, str]:
    """递归收集目录内所有文件的 {相对路径: SHA-256}。目录不存在返回空字典。"""
    out: dict[str, str] = {}
    if not dir_path.is_dir():
        return out
    for path in sorted(dir_path.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(dir_path)).replace("\\", "/")
            out[rel] = io.sha256_file(path)
    return out


def index_records_from(payloads: Mapping[str, bytes]) -> list[dict[str, Any]]:
    """纯函数：由 {文件名: 字节} 生成 _index.json 的文件记录（含 SHA-256）。

    抽成纯函数便于 self_test 在不落盘的情况下校验哈希与结构。
    """
    records: list[dict[str, Any]] = []
    for name in sorted(payloads):
        body = payloads[name]
        records.append({
            "file": name,
            "sha256": io.sha256_bytes(body),
            "size_bytes": len(body),
        })
    return records


def assess_independence(baseline_dir: Path,
                        cli_text: str) -> IndependenceReport:
    """程序化断言 044_baseline 目录不与 046 改进实现共享任何文件/代码。

    * 文件哈希：若 046 产物目录存在，比较两目录文件 SHA-256 集合的交叉；
      缺失则如实记录 improved_exists=False / status=improved_artifact_absent_recorded，
      绝不伪造一个改进实现来让校验"通过"。
    * 模块依赖：扫描独立入口脚本的 import，要求全部为标准库白名单模块，
      且正文不含 046 / improved_implementation / research_agent 标记。
    """
    improved = improved_artifact_dir()
    improved_exists = improved.is_dir()
    base_hashes = collect_file_hashes(baseline_dir)
    improved_hashes = collect_file_hashes(improved) if improved_exists else {}
    shared = sorted(set(base_hashes.values()) & set(improved_hashes.values()))
    imports = scan_module_imports(cli_text)
    non_stdlib = sorted(set(imports) - STDLIB_MODULES)
    forbidden = scan_forbidden_references(cli_text)
    if improved_exists:
        status = "checked_no_overlap" if not shared else "checked_overlap_found"
    else:
        status = "improved_artifact_absent_recorded"
    return IndependenceReport(
        baseline_dir=str(baseline_dir),
        improved_dir=str(improved),
        improved_exists=improved_exists,
        baseline_file_count=len(base_hashes),
        improved_file_count=len(improved_hashes),
        baseline_hashes=sorted(set(base_hashes.values())),
        improved_hashes=sorted(set(improved_hashes.values())),
        shared_hashes=shared,
        module_imports=imports,
        non_stdlib_imports=non_stdlib,
        forbidden_references=forbidden,
        status=status,
    )


# ---------------------------------------------------------------------------
# 4. 独立基线程序的源码（业务产物，不是批量生成步骤代码的脚本）
#
#    这是一份完整、独立、仅依赖标准库的基线程序。本步骤把它写入
#    044_baseline/baseline_cli.py，随后通过 subprocess 真实执行：
#      python baseline_cli.py                  -> 从 samples.json/params.json 产出全部预测文件
#      python baseline_cli.py --verify         -> 单命令重跑并比对 predictions.json 哈希
#    其算法与上面的 fit_model/predict_tokens 同源同公式，保证可用 model.json
#    做独立复算；输出全部确定性、无时间戳，两次运行字节一致。
# ---------------------------------------------------------------------------

BASELINE_PROGRAM = r'''# -*- coding: utf-8 -*-
"""Standalone deterministic baseline for step 044 (stdlib only).

Two phases: FIT (seeded stratified split + word-frequency multinomial
naive Bayes with Laplace smoothing) and PREDICT (per-record log score,
softmax confidence). Run with no arguments for a single-command reproduction,
or with --verify to recompute and compare the committed prediction hash.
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

ALGO = "multinomial_naive_bayes_wordfreq"
VERSION = "1.0.0"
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
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def deterministic_split(samples, params):
    rng = random.Random(int(params["seed"]))
    by_label = {}
    for sample in samples:
        by_label.setdefault(str(sample["label"]), []).append(str(sample["id"]))
    train_ids = []
    test_ids = []
    split_map = {}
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


def build_vocabulary(train_samples, params):
    freq = {}
    for sample in train_samples:
        for token in tokenize(sample["text"], params):
            freq[token] = freq.get(token, 0) + 1
    vocab = sorted(freq)
    limit = int(params["max_features"])
    if 0 < limit < len(vocab):
        ranked = sorted(vocab, key=lambda t: (-freq[t], t))
        vocab = sorted(ranked[:limit])
    return vocab


def fit_model(train_samples, labels, params):
    alpha = float(params["smoothing_alpha"])
    vocab = build_vocabulary(train_samples, params)
    vset = set(vocab)
    class_doc_count = {c: 0 for c in labels}
    class_token_total = {c: 0 for c in labels}
    token_count = {c: {t: 0 for t in vocab} for c in labels}
    for sample in train_samples:
        label = str(sample["label"])
        toks = [t for t in tokenize(sample["text"], params) if t in vset]
        class_doc_count[label] += 1
        class_token_total[label] += len(toks)
        for token, count in token_counts(toks).items():
            token_count[label][token] += count
    n_train = len(train_samples)
    n_labels = len(labels)
    v_size = len(vocab)
    log_prior = {}
    log_prob = {}
    for label in labels:
        log_prior[label] = math.log(
            (class_doc_count[label] + alpha) / (n_train + alpha * n_labels))
        denom = class_token_total[label] + alpha * v_size
        row = {}
        for token in vocab:
            row[token] = math.log((token_count[label][token] + alpha) / denom)
        log_prob[label] = row
    model = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": int(params["seed"]),
        "labels": list(labels),
        "vocab": list(vocab),
        "log_prior": log_prior,
        "log_prob": log_prob,
        "class_doc_count": class_doc_count,
        "class_token_total": class_token_total,
        "n_train": n_train,
        "n_test": 0,
        "train_ids": [],
        "test_ids": [],
        "smoothing_alpha": alpha,
        "vocab_size": v_size,
    }
    return model


def score_tokens(model, tokens, label):
    value = model["log_prior"][label]
    row = model["log_prob"][label]
    for token, count in sorted(token_counts(tokens).items()):
        if token in row:
            value += count * row[token]
    return value


def softmax(log_scores):
    maximum = max(log_scores.values())
    exps = {}
    for key in sorted(log_scores):
        exps[key] = math.exp(log_scores[key] - maximum)
    total = sum(exps.values())
    probs = {}
    for key in sorted(exps):
        probs[key] = exps[key] / total
    return probs


def predict_tokens(model, tokens, tie_break):
    labels = sorted(model["labels"])
    log_scores = {c: score_tokens(model, tokens, c) for c in labels}
    if tie_break == "prior":
        best = max(labels, key=lambda c: (log_scores[c], model["log_prior"][c]))
    else:
        best = max(labels, key=lambda c: log_scores[c])
    probs = softmax(log_scores)
    score = round(probs[best], 9)
    ranked = sorted(log_scores.values(), reverse=True)
    margin = round(ranked[0] - ranked[1], 9) if len(ranked) > 1 else 0.0
    rounded_log = {c: round(log_scores[c], 9) for c in labels}
    return best, score, margin, rounded_log


def compute(samples, params):
    labels = sorted(params["labels"])
    train_ids, test_ids, split_map = deterministic_split(samples, params)
    train_set = set(train_ids)
    train_samples = [s for s in samples if str(s["id"]) in train_set]
    model = fit_model(train_samples, labels, params)
    model["train_ids"] = sorted(train_ids)
    model["test_ids"] = sorted(test_ids)
    model["n_test"] = len(test_ids)
    records = []
    for sample in samples:
        toks = tokenize(sample["text"], params)
        predicted, score, margin, log_scores = predict_tokens(
            model, toks, str(params["tie_break"]))
        expected = str(sample["label"])
        rec = {
            "id": str(sample["id"]),
            "expected": expected,
            "predicted": predicted,
            "correct": predicted == expected,
            "score": score,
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
    }
    return result, model


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def render_csv(records):
    buf = io.StringIO(newline="")
    cols = ["id", "expected", "predicted", "correct", "score", "margin", "split"]
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for rec in records:
        writer.writerow({
            "id": rec["id"],
            "expected": rec["expected"],
            "predicted": rec["predicted"],
            "correct": int(rec["correct"]),
            "score": rec["score"],
            "margin": rec["margin"],
            "split": rec["split"],
        })
    return buf.getvalue()


def render_jsonl(records):
    lines = [json.dumps(rec, ensure_ascii=False, sort_keys=True)
             for rec in records]
    return "\n".join(lines) + ("\n" if lines else "")


def render_md(result):
    lines = []
    lines.append("# Baseline predictions")
    lines.append("")
    lines.append("Deterministic word-frequency baseline; synthetic self-test material only.")
    lines.append("")
    lines.append("| id | expected | predicted | correct | score | margin | split |")
    lines.append("|---|---|---|---|---|---|---|")
    for rec in result["records"]:
        lines.append("| {id} | {expected} | {predicted} | {correct} | "
                     "{score} | {margin} | {split} |".format(**rec))
    lines.append("")
    s = result["summary"]
    lines.append("Records: {n_samples}; correct: {n_correct}; rate: {correct_rate}.".format(**s))
    return "\n".join(lines) + "\n"


def fingerprint(model, result, code_path):
    code_hash = sha256_bytes(Path(code_path).read_bytes())
    params_hash = sha256_bytes(
        json.dumps(result["params"], ensure_ascii=False,
                   sort_keys=True).encode("utf-8"))
    model_hash = sha256_bytes(serialize(model))
    pred_hash = sha256_bytes(serialize(result))
    fp = {
        "algorithm": ALGO,
        "version": VERSION,
        "seed": result["seed"],
        "code_sha256": code_hash,
        "params_sha256": params_hash,
        "model_sha256": model_hash,
        "predictions_sha256": pred_hash,
    }
    return fp


def write_all(out_dir, result, model, code_path):
    (out_dir / "predictions.json").write_bytes(serialize(result))
    (out_dir / "model.json").write_bytes(serialize(model))
    (out_dir / "predictions.csv").write_text(
        render_csv(result["records"]), encoding="utf-8")
    (out_dir / "predictions.jsonl").write_text(
        render_jsonl(result["records"]), encoding="utf-8")
    (out_dir / "predictions.md").write_text(
        render_md(result), encoding="utf-8")
    (out_dir / "version_fingerprint.json").write_bytes(
        serialize(fingerprint(model, result, code_path)))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="step 044 standalone baseline program")
    here = Path(__file__).resolve().parent
    parser.add_argument("--input", default=str(here / "samples.json"))
    parser.add_argument("--params", default=str(here / "params.json"))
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
        committed = (out_dir / "predictions.json").read_bytes()
        ok = committed == pred_bytes
        report = {
            "verify": ok,
            "sha256": sha256_bytes(pred_bytes),
            "bytes": len(pred_bytes),
        }
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0 if ok else 3
    code_path = str(Path(__file__).resolve())
    write_all(out_dir, result, model, code_path)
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
# 5. 输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_params(ctx: Any, raw: Mapping[str, Any]) -> BaselineParams:
    """合并默认参数、输入参数与 ctx.config_value 覆盖，并做边界校验。"""
    merged = dict(DEFAULT_PARAMS)
    for key in ALLOWED_PARAM_KEYS:
        if key in raw:
            merged[key] = raw[key]
    for key in sorted(ALLOWED_PARAM_KEYS):
        override = ctx.config_value("baseline_" + key, None)
        if override is not None:
            merged[key] = override
    params = BaselineParams(
        seed=int(merged["seed"]),
        smoothing_alpha=float(merged["smoothing_alpha"]),
        lowercase=bool(merged["lowercase"]),
        remove_stopwords=bool(merged["remove_stopwords"]),
        min_token_len=int(merged["min_token_len"]),
        train_fraction=float(merged["train_fraction"]),
        max_features=int(merged["max_features"]),
        tie_break=str(merged["tie_break"]),
    )
    params.validate()
    return params


def load_payload(ctx: Any) -> BaselineInput:
    """用 ctx.require_input('044_input', kind='json') 装载并校验带标签样本集。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(payload, dict):
        raise BaselineInputError("044_input.json 顶层必须是对象")
    if not bool(payload.get("synthetic")):
        raise BaselineInputError("044_input.json 必须显式标注 synthetic=true")
    notice = str(payload.get("notice", ""))
    if "SYNTHETIC" not in notice.upper():
        raise BaselineInputError("044_input.json 缺少合成材料声明 notice")
    raw_labels = payload.get("labels")
    if not isinstance(raw_labels, list) or len(raw_labels) < 2:
        raise BaselineInputError("labels 至少需要两个类别")
    labels = [str(x) for x in raw_labels]
    if len(set(labels)) != len(labels):
        raise BaselineInputError("labels 存在重复类别")
    raw_samples = payload.get("samples")
    if not isinstance(raw_samples, list) or len(raw_samples) < 4:
        raise BaselineInputError("samples 至少需要 4 条带标签样本")
    samples: list[Sample] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_samples):
        if not isinstance(item, Mapping):
            raise BaselineInputError(f"samples[{index}] 不是对象")
        sample = Sample.from_dict(item)
        if not sample.is_usable:
            raise BaselineInputError(f"samples[{index}] 缺 id/text/label 字段")
        if sample.label not in labels:
            raise BaselineInputError(
                f"samples[{index}].label={sample.label!r} 不在 labels 集合内")
        if sample.id in seen:
            raise BaselineInputError(f"samples[{index}].id 重复：{sample.id}")
        seen.add(sample.id)
        samples.append(sample)
    raw_params = payload.get("baseline_params", {})
    if not isinstance(raw_params, Mapping):
        raise BaselineInputError("baseline_params 必须是对象")
    params = effective_params(ctx, raw_params)
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return BaselineInput(
        samples=samples,
        labels=labels,
        params=params,
        data_origin=origin,
        notice=notice,
        label_noise_note=str(payload.get("label_noise_note", "")),
    )


# ---------------------------------------------------------------------------
# 6. 渲染辅助：把真实字段渲染为多格式文本/目录文件
# ---------------------------------------------------------------------------


def render_readme(params: BaselineParams, n_samples: int) -> str:
    """目录内运行说明：给出一键运行与单命令校验命令，不写研究结论。"""
    lines = [
        "# 044_baseline · 独立基线目录",
        "",
        "本目录是一个独立、自包含的基线实现：含独立入口脚本、独立参数、",
        "独立样本快照、独立输出与版本指纹。全部内容仅依赖 Python 标准库。",
        "",
        "## 文件",
        "",
        "- `baseline_cli.py`：独立入口脚本（训练/拟合 + 预测，一键运行）。",
        "- `params.json`：登记的基线参数（含固定种子）。",
        "- `samples.json`：带标签样本快照（本目录自持，无需外部数据）。",
        "- `model.json`：阶段一 FIT 产出的词表与 log 概率参数。",
        "- `predictions.json` / `.csv` / `.jsonl` / `.md`：逐条预测的多格式渲染。",
        "- `version_fingerprint.json`：算法/版本/参数/模型/代码/预测的 SHA-256 指纹。",
        "- `_index.json`：目录内每个文件的 SHA-256 清单。",
        "",
        "## 一键运行",
        "",
        "```bash",
        "python baseline_cli.py",
        "```",
        "",
        "从 `samples.json` 与 `params.json` 读输入，真实完成分层划分、词频拟合、",
        "逐条打分，并写出全部预测文件与版本指纹。输出不含时间戳，可重复。",
        "",
        "## 单命令重跑并验证输出哈希一致",
        "",
        "```bash",
        "python baseline_cli.py --verify",
        "```",
        "",
        "该命令在内存中重新计算 predictions.json 的字节并与已落盘文件比对，",
        "一致则打印其 SHA-256 并返回码 0，否则返回码 3。",
        "",
        "## 口径说明",
        "",
        f"- 种子 seed={int(params.seed)}；训练比例 train_fraction={float(params.train_fraction)}。",
        f"- 本目录样本数 {n_samples} 条，来自自检/录入输入，非本程序臆造。",
        "- 本目录仅实现并登记基线，不评价其与任何改进方法的相对优劣。",
        "- 材料标记：SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE。",
    ]
    return "\n".join(lines) + "\n"


def run_cli(cli_path: Path, args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess:
    """用管理版解释器真实执行独立入口脚本；不吞掉任何失败。"""
    command = [sys.executable, str(cli_path)] + list(args)
    return subprocess.run(
        command, cwd=str(cwd), capture_output=True, text=True, timeout=180)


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


def render_step_report(spec: Any, baseline_input: BaselineInput,
                       predictions: Mapping[str, Any],
                       determinism: DeterminismReport,
                       independence: IndependenceReport,
                       checks: Sequence[Check]) -> str:
    """渲染 044_report.md：全部字段来自真实执行/真实产物，不写结论性文字。"""
    summary = dict(predictions.get("summary", {}))
    lines = [
        "# 步骤 044/100 · baseline_implementation 实现与验收报告",
        "",
        "> 本报告由本次真实执行结果生成；数据、指标、哈希、断言均取自落盘产物，",
        "> 不手写研究结论，不把格式校验说成已查证。",
        "",
        "## 1. 步骤规格（来源 steps_data.py / SKILL.md）",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["步骤", f"{spec.number}/100"],
             ["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["产物路径", spec.artifact],
             ["验收标准", spec.acceptance],
             ["是否人工步骤", "否"]],
        ),
        "## 2. 真实实现的基线算法",
        "",
        "- 阶段一 FIT：固定种子分层划分 → 排序词表 → 类别词频/文档数统计 →",
        "  拉普拉斯平滑计算 log 先验与 log 条件概率（多项式词频模型）。",
        "- 阶段二 PREDICT：逐条按 log 打分取最大类别（确定性平局规则），",
        "  softmax 输出置信分数与间隔，记录 id/期望/预测/是否正确/分数。",
        "- 全部计算在 `044_baseline/baseline_cli.py` 中由标准库真实执行，",
        "  本步骤通过 subprocess 运行该程序并对产物做字节级与哈希级复核。",
        "",
        "## 3. 本次运行指标（来自产物）",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["样本数", summary.get("n_samples", 0)],
             ["命中数", summary.get("n_correct", 0)],
             ["命中率", summary.get("correct_rate", 0.0)],
             ["训练/测试条数",
              f"{summary.get('n_train', 0)}/{summary.get('n_test', 0)}"],
             ["种子", baseline_input.params.seed],
             ["独立程序 predictions.json SHA-256", determinism.run1_sha256],
             ["确定性复跑字节一致", determinism.byte_identical],
             ["046 改进实现产物是否检出", independence.improved_exists],
             ["独立性校验状态", independence.status]],
        ),
        "## 4. 一键运行与复现",
        "",
        "```bash",
        "python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py",
        "python 044_baseline_implementation/outputs/044_baseline/baseline_cli.py --verify",
        "```",
        "",
        "## 5. 与改进实现无共享代码（静态校验）",
        "",
        io.markdown_table(
            ["项", "值"],
            [["基线目录文件数", independence.baseline_file_count],
             ["046 目录文件数", independence.improved_file_count],
             ["哈希集合交叉数", len(independence.shared_hashes)],
             ["入口脚本依赖模块", ", ".join(independence.module_imports)],
             ["非标准库依赖", ", ".join(independence.non_stdlib_imports) or "无"],
             ["改进实现引用标记", ", ".join(independence.forbidden_references) or "无"],
             ["结论", independence.status]],
        ),
        "046 产物缺失时如实记录为未检出，不伪造改进实现来满足校验。",
        "",
        "## 6. 验收断言逐条结果",
        "",
        io.markdown_table(
            ["断言", "通过", "依据", "证据文件"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ),
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 7. 内嵌自测（不依赖任何外部文件或网络，确定性）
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


def self_test() -> list[dict[str, Any]]:
    """覆盖本模块关键函数：已知参考值、数值内核、往返一致、确定性。"""
    cases: list[dict[str, Any]] = []

    # 规格契约
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_is_dir",
                       spec_of(STEP_NUM).artifact_is_dir, True))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_DIR))
    cases.append(_case("improved_artifact_rel",
                       spec_of(IMPROVED_STEP_NUM).artifact_rel, "046_improved"))

    # 编辑距离（已知参考值）
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))

    # 数值内核（已知参考值）
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-9))
    cases.append(_case("chi2_sf_1df", chi2_sf_1df(3.84146), 0.05,
                       tolerance=1e-4))
    cases.append(_case("chi2_sf_1df_zero", chi2_sf_1df(0.0), 1.0))
    cases.append(_case("sha256_empty", sha256_hex(""), EMPTY_SHA256))

    # 文本规范化与分词
    cases.append(_case("normalize_lower",
                       normalize_text("  AbC  123 ", True), "  abc  123 "))
    cases.append(_case("normalize_keep_case",
                       normalize_text("AbC", False), "AbC"))
    mini_params = BaselineParams(
        seed=7, smoothing_alpha=1.0, lowercase=True,
        remove_stopwords=False, min_token_len=1, train_fraction=0.75,
        max_features=0, tie_break="lexicographic")
    cases.append(_case("tokenize_basic",
                       tokenize("Aa bb cc", mini_params), ["aa", "bb", "cc"]))
    sw_params = BaselineParams(
        seed=7, smoothing_alpha=1.0, lowercase=True,
        remove_stopwords=True, min_token_len=2, train_fraction=0.75,
        max_features=0, tie_break="lexicographic")
    cases.append(_case("tokenize_stopwords",
                       tokenize("the aa and bb", sw_params), ["aa", "bb"]))
    len_params = BaselineParams(
        seed=7, smoothing_alpha=1.0, lowercase=True,
        remove_stopwords=False, min_token_len=3, train_fraction=0.75,
        max_features=0, tie_break="lexicographic")
    cases.append(_case("tokenize_min_len",
                       tokenize("aa bbb cccc", len_params), ["bbb", "cccc"]))
    cases.append(_case("token_counts",
                       token_counts(["a", "b", "a"]), {"a": 2, "b": 1}))

    # 相似度内核
    cases.append(_case("jaccard_identical",
                       jaccard(["a", "b"], ["a", "b"]), 1.0))
    cases.append(_case("jaccard_disjoint",
                       jaccard(["a"], ["b"]), 0.0))
    cases.append(_case("jaccard_half", jaccard(["a", "b"], ["a", "c"]),
                       1.0 / 3.0, tolerance=1e-12))
    cases.append(_case("cosine_identical",
                       cosine_similarity({"a": 1, "b": 2}, {"a": 1, "b": 2}),
                       1.0, tolerance=1e-12))
    cases.append(_case("cosine_orthogonal",
                       cosine_similarity({"a": 1}, {"b": 1}), 0.0))

    # 微型数据集（确定性、可分）
    mini_samples = [
        Sample("m1", "aa aa bb", "A"),
        Sample("m2", "aa bb bb", "A"),
        Sample("m3", "xx xx yy", "B"),
        Sample("m4", "xx yy yy", "B"),
    ]
    mini_labels = ["A", "B"]
    t1, te1, sm1 = deterministic_split(mini_samples, mini_params)
    t2, te2, sm2 = deterministic_split(mini_samples, mini_params)
    cases.append(_case("split_reproducible", (t1, te1, sm1), (t2, te2, sm2)))
    cases.append(_case("split_covers_all", len(t1) + len(te1), 4))
    train_labels = sorted({s.label for s in mini_samples if s.id in set(t1)})
    cases.append(_case("split_both_classes_in_train", train_labels,
                       ["A", "B"]))
    cases.append(_case("vocab_sorted",
                       build_vocabulary(mini_samples, mini_params),
                       ["aa", "bb", "xx", "yy"]))

    fitted = fit_model(mini_samples, mini_labels, mini_params)
    cases.append(_case("fit_vocab_size", fitted.vocab_size, 4))
    cases.append(_case("fit_prior_A", fitted.log_prior["A"],
                       math.log((2 + 1.0) / (4 + 1.0 * 2)), tolerance=1e-12))
    cases.append(_case("fit_model_consistent", fitted.is_consistent, True))
    cases.append(_case("score_tokens_m1_A_gt_B",
                       score_tokens(fitted, ["aa", "aa", "bb"], "A") >
                       score_tokens(fitted, ["aa", "aa", "bb"], "B"), True))
    pred_m1 = predict_tokens(fitted, ["aa", "aa", "bb"], "lexicographic")
    pred_m3 = predict_tokens(fitted, ["xx", "xx", "yy"], "lexicographic")
    cases.append(_case("predict_m1_label", pred_m1[0], "A"))
    cases.append(_case("predict_m3_label", pred_m3[0], "B"))
    cases.append(_case("predict_score_bounded",
                       0.0 <= pred_m1[1] <= 1.0, True))
    cases.append(_case("softmax_sums_one",
                       abs(sum(softmax({"A": -1.0, "B": -2.0}).values()) - 1.0)
                       <= 1e-12, True))

    result_a = run_pipeline(mini_samples, mini_labels, mini_params)
    result_b = run_pipeline(mini_samples, mini_labels, mini_params)
    cases.append(_case("pipeline_labels",
                       [r.predicted for r in result_a.records],
                       ["A", "A", "B", "B"]))
    cases.append(_case("pipeline_n_records", result_a.n_records, 4))
    cases.append(_case("pipeline_all_correct",
                       all(r.correct for r in result_a.records), True))
    cases.append(_case("pipeline_correct_flag_consistent",
                       all(r.correct == (r.predicted == r.expected)
                           for r in result_a.records), True))
    cases.append(_case("serialize_deterministic_bytes",
                       serialize_result(result_a) == serialize_result(result_b),
                       True))
    cases.append(_case("serialize_is_bytes",
                       isinstance(serialize_result(result_a), bytes), True))
    matrix = confusion_matrix(result_a.records, mini_labels)
    cases.append(_case("confusion_AA", matrix["A"]["A"], 2))
    cases.append(_case("confusion_BB", matrix["B"]["B"], 2))
    cases.append(_case("confusion_AB", matrix["A"]["B"], 0))
    cases.append(_case("summarize_n_correct",
                       summarize(result_a.records)["n_correct"], 4))
    cases.append(_case("summarize_rate",
                       summarize(result_a.records)["correct_rate"], 1.0))

    # 参数校验
    bad_params = BaselineParams(smoothing_alpha=0.0)
    raised = False
    try:
        bad_params.validate()
    except BaselineParamError:
        raised = True
    cases.append(_case("params_validate_raises", raised, True))

    # 静态校验内核
    cases.append(_case("scan_imports",
                       scan_module_imports("import json\nfrom pathlib import Path\nimport os\n"),
                       ["json", "os", "pathlib"]))
    cases.append(_case("forbidden_refs_clean",
                       scan_forbidden_references("import math\nimport json\n"), []))
    cases.append(_case("forbidden_refs_detected",
                       scan_forbidden_references("import research_agent\n"),
                       ["research_agent"]))
    cases.append(_case("stdlib_only",
                       sorted(set(scan_module_imports("import json\nimport math\n"))
                              - STDLIB_MODULES), []))

    # 目录索引纯函数（已知参考哈希：sha256("abc")）
    idx = index_records_from({"a.txt": b"abc"})
    cases.append(_case("index_record_count", len(idx), 1))
    cases.append(_case("index_record_sha256", idx[0]["sha256"],
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("index_record_size", idx[0]["size_bytes"], 3))

    # 独立复算一致性：从 FittedModel.to_dict() 重建模型后打分应一致
    rebuilt = FittedModel.from_dict(fitted.to_dict())
    re_pred = predict_tokens(rebuilt, ["aa", "aa", "bb"], "lexicographic")
    cases.append(_case("recompute_from_model_matches", re_pred, pred_m1))

    # dataclass JSON 往返一致（全部写进自测）
    sample = Sample("s1", "some text", "set_a")
    cases.append(_case("roundtrip_sample",
                       Sample.from_dict(sample.to_dict()).to_dict(),
                       sample.to_dict()))
    params = BaselineParams(seed=99, smoothing_alpha=0.5, lowercase=False,
                            remove_stopwords=True, min_token_len=3,
                            train_fraction=0.6, max_features=10,
                            tie_break="prior")
    cases.append(_case("roundtrip_params",
                       BaselineParams.from_dict(params.to_dict()).to_dict(),
                       params.to_dict()))
    cases.append(_case("roundtrip_model",
                       FittedModel.from_dict(fitted.to_dict()).to_dict(),
                       fitted.to_dict()))
    rec = result_a.records[0]
    cases.append(_case("roundtrip_prediction",
                       PredictionRecord.from_dict(rec.to_dict()).to_dict(),
                       rec.to_dict()))
    cases.append(_case("roundtrip_result",
                       BaselineResult.from_dict(result_a.to_dict()).to_dict(),
                       result_a.to_dict()))
    ind = IndependenceReport(
        baseline_dir="b", improved_dir="i", improved_exists=False,
        baseline_file_count=3, improved_file_count=0,
        baseline_hashes=["h1", "h2"], improved_hashes=[],
        shared_hashes=[], module_imports=["json"], non_stdlib_imports=[],
        forbidden_references=[], status="improved_artifact_absent_recorded")
    cases.append(_case("roundtrip_independence",
                       IndependenceReport.from_dict(ind.to_dict()).to_dict(),
                       ind.to_dict()))
    cases.append(_case("independence_absent_is_independent",
                       ind.independent, True))
    det = DeterminismReport(command="python baseline_cli.py --verify",
                            run1_sha256="aa", run2_sha256="aa",
                            byte_identical=True, verify_returncode=0,
                            verify_reported_sha256="aa", n_bytes=10)
    cases.append(_case("roundtrip_determinism",
                       DeterminismReport.from_dict(det.to_dict()).to_dict(),
                       det.to_dict()))
    cases.append(_case("determinism_report_passed", det.passed, True))
    binp = BaselineInput(samples=mini_samples, labels=mini_labels,
                         params=mini_params, data_origin="SYNTHETIC_SELFTEST")
    cases.append(_case("roundtrip_input",
                       BaselineInput.from_dict(binp.to_dict()).to_dict(),
                       binp.to_dict()))

    # 独立程序源码自身的静态性质（不落盘）
    cases.append(_case("program_source_compiles",
                       _source_compiles(BASELINE_PROGRAM), True))
    cases.append(_case("program_imports_stdlib_only",
                       sorted(set(scan_module_imports(BASELINE_PROGRAM))
                              - STDLIB_MODULES), []))
    cases.append(_case("program_no_forbidden_refs",
                       scan_forbidden_references(BASELINE_PROGRAM), []))
    cases.append(_case("program_has_run_and_main",
                       "def run(" in BASELINE_PROGRAM or
                       "def main(" in BASELINE_PROGRAM, True))
    return cases


def _source_compiles(source: str) -> bool:
    """纯函数：判断一段 Python 源码能否被 compile() 接受（供自测用）。"""
    try:
        compile(source, "baseline_cli.py", "exec")
    except SyntaxError:
        return False
    return True


# ---------------------------------------------------------------------------
# 8. 步骤实现
# ---------------------------------------------------------------------------


class Step044(Step):
    """044 baseline_implementation：生成独立基线目录并程序化校验其真实可运行性。"""

    SPEC_NUM = 44  # 与 steps_data.py 的 num=44 对应（审计按字面量校验）
    requires_human = False
    description = ("实现确定性词频基线：产出独立可一键运行的 044_baseline 目录，"
                   "校验逐条预测、确定性复跑字节一致、与 046 无共享代码")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.input_payload: BaselineInput | None = None
        self.baseline_dir: Path | None = None
        self.cli_path: Path | None = None
        self.predictions_payload: dict[str, Any] = {}
        self.model_payload: dict[str, Any] = {}
        self.fingerprint_payload: dict[str, Any] = {}
        self.index_payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.determinism: DeterminismReport | None = None
        self.independence: IndependenceReport | None = None
        self.upstream_available: bool = False
        self.verify_stdout: dict[str, Any] = {}

    def _load(self) -> None:
        self.input_payload = load_payload(self.ctx)
        # 可选上游 028 条件矩阵：存在则纳入数据血缘，缺失如实记录、不作失败。
        view = self.ctx.upstream(UPSTREAM_CONDITION_MATRIX_NUM, optional=True)
        self.upstream_available = view is not None and view.exists

    def _prepare_baseline_dir(self) -> None:
        assert self.input_payload is not None
        store = self.store
        self.baseline_dir = store.resolve(ARTIFACT_DIR)
        self.baseline_dir.mkdir(parents=True, exist_ok=True)
        self.cli_path = self.baseline_dir / PROGRAM_NAME
        # 独立入口脚本（业务产物：基线程序本身，不是批量生成步骤代码的脚本）。
        store.write_text(f"{ARTIFACT_DIR}/{PROGRAM_NAME}", BASELINE_PROGRAM)
        # 独立参数：把有效参数与允许类别一并登记，供目录自持运行。
        params_payload = dict(self.input_payload.params.to_dict())
        params_payload["labels"] = list(self.input_payload.labels)
        store.write_json(f"{ARTIFACT_DIR}/{PARAMS_NAME}", params_payload)
        # 独立样本快照：目录自持，无需外部数据即可一键运行。
        samples_payload = {
            "data_origin": self.input_payload.data_origin,
            "samples": [s.to_dict() for s in self.input_payload.samples],
        }
        store.write_json(f"{ARTIFACT_DIR}/{SAMPLES_NAME}", samples_payload)
        store.write_text(
            f"{ARTIFACT_DIR}/{README_NAME}",
            render_readme(self.input_payload.params,
                          len(self.input_payload.samples)))

    def _execute_program(self) -> None:
        assert self.cli_path is not None and self.baseline_dir is not None
        proc = run_cli(self.cli_path, [], self.baseline_dir)
        if proc.returncode != 0:
            raise BaselineRunError(
                f"独立入口脚本运行失败 rc={proc.returncode}: "
                f"{proc.stderr[-300:]}")
        for name in (PREDICTIONS_JSON, MODEL_NAME, PREDICTIONS_CSV,
                     PREDICTIONS_JSONL, PREDICTIONS_MD, FINGERPRINT_NAME):
            if not (self.baseline_dir / name).is_file():
                raise BaselineRunError(f"独立入口脚本未产出 {name}")
        self.predictions_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}")
        self.model_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{MODEL_NAME}")
        self.fingerprint_payload = self.store.read_json(
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}")

    def _verify_determinism(self) -> None:
        assert self.cli_path is not None and self.baseline_dir is not None
        run1_bytes = (self.baseline_dir / PREDICTIONS_JSON).read_bytes()
        hash1 = io.sha256_bytes(run1_bytes)
        verify_dir = Path(tempfile.mkdtemp(prefix="044_verify_"))
        try:
            proc2 = run_cli(self.cli_path,
                            ["--output-dir", str(verify_dir)],
                            self.baseline_dir)
            if proc2.returncode != 0:
                raise DeterminismError(
                    f"第二次独立运行失败 rc={proc2.returncode}: "
                    f"{proc2.stderr[-300:]}")
            run2_path = verify_dir / PREDICTIONS_JSON
            if not run2_path.is_file():
                raise DeterminismError("第二次运行未产出 predictions.json")
            run2_bytes = run2_path.read_bytes()
            hash2 = io.sha256_bytes(run2_bytes)
            identical = (run1_bytes == run2_bytes) and (hash1 == hash2)
        finally:
            shutil.rmtree(verify_dir, ignore_errors=True)
        # 单命令重跑并验证输出哈希一致。
        proc3 = run_cli(self.cli_path, ["--verify"], self.baseline_dir)
        self.verify_stdout = parse_cli_stdout(proc3.stdout)
        verify_hash = str(self.verify_stdout.get("sha256", ""))
        self.determinism = DeterminismReport(
            command=f"python {PROGRAM_NAME} --verify",
            run1_sha256=hash1,
            run2_sha256=hash2,
            byte_identical=identical,
            verify_returncode=int(proc3.returncode),
            verify_reported_sha256=verify_hash,
            n_bytes=len(run1_bytes),
        )

    def _build_index(self) -> None:
        assert self.baseline_dir is not None
        files = sorted(
            p for p in self.baseline_dir.rglob("*")
            if p.is_file() and p.name != INDEX_NAME)
        records = []
        for path in files:
            rel = str(path.relative_to(self.baseline_dir)).replace("\\", "/")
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

    def _assess_independence(self) -> None:
        assert self.baseline_dir is not None
        self.independence = assess_independence(self.baseline_dir,
                                                BASELINE_PROGRAM)

    def _declared_artifacts(self) -> list[str]:
        assert self.baseline_dir is not None
        names: list[str] = []
        for path in sorted(self.baseline_dir.rglob("*")):
            if path.is_file():
                rel = str(path.relative_to(self.store.base)).replace("\\", "/")
                names.append(rel)
        names.extend([ARTIFACT_REPORT, ARTIFACT_SELFTEST,
                      ARTIFACT_VERIFICATION, ARTIFACT_INDEPENDENCE,
                      ARTIFACT_DETERMINISM])
        return names

    def _write_step_artifacts(self, checks: Sequence[Check]) -> None:
        assert self.input_payload is not None
        assert self.determinism is not None and self.independence is not None
        self.selftest_results = self_test()
        self.store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        })
        self.store.write_json(ARTIFACT_DETERMINISM,
                              self.determinism.to_dict())
        self.store.write_json(ARTIFACT_INDEPENDENCE,
                              self.independence.to_dict())
        verification_payload = {
            "algorithm": MODEL_ALGORITHM,
            "version": MODEL_VERSION,
            "n_samples": len(self.input_payload.samples),
            "index_file_count": self.index_payload.get("count", 0),
            "predictions_sha256": self.determinism.run1_sha256,
            "determinism_byte_identical": self.determinism.byte_identical,
            "verify_returncode": self.determinism.verify_returncode,
            "improved_046_exists": self.independence.improved_exists,
            "independence_status": self.independence.status,
            "shared_hash_count": len(self.independence.shared_hashes),
            "upstream_028_available": self.upstream_available,
            "data_origin": self.input_payload.data_origin,
            "notice": self.input_payload.notice,
        }
        self.store.write_json(ARTIFACT_VERIFICATION, verification_payload)
        report = render_step_report(
            self.spec, self.input_payload, self.predictions_payload,
            self.determinism, self.independence, checks)
        self.store.write_text(ARTIFACT_REPORT, report)

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._prepare_baseline_dir()
        self._execute_program()
        self._verify_determinism()
        self._build_index()
        self._assess_independence()
        preview_checks = self._checks()
        self._write_step_artifacts(preview_checks)
        final_checks = self._checks()
        summary = dict(self.predictions_payload.get("summary", {}))
        return self.ctx.result(
            artifacts=self._declared_artifacts(),
            metrics={
                "n_samples": len(self.input_payload.samples)
                if self.input_payload else 0,
                "n_correct": summary.get("n_correct", 0),
                "correct_rate": summary.get("correct_rate", 0.0),
                "n_train": summary.get("n_train", 0),
                "n_test": summary.get("n_test", 0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "determinism_byte_identical": self.determinism.byte_identical,
                "determinism_sha256": self.determinism.run1_sha256,
                "independence_status": self.independence.status,
                "improved_046_exists": self.independence.improved_exists,
                "shared_hash_count": len(self.independence.shared_hashes),
                "upstream_028_available": self.upstream_available,
                "data_origin": self.input_payload.data_origin
                if self.input_payload else "",
            },
            note=("基线算法在 044_baseline/ 内由独立入口脚本真实拟合与逐条预测；"
                  "程序化校验确定性复跑字节一致、目录 _index.json 哈希一致、"
                  "与 046 改进实现无共享代码（缺失如实记录）。"),
        )

    def _checks(self) -> list[Check]:
        """把 044 验收标准逐条转成基于产物内容/真实复算的断言。"""
        checks: list[Check] = []
        if self.input_payload is None or self.baseline_dir is None:
            return [Check("dataset_loaded", False, "输入未装载")]
        dir_path = self.baseline_dir
        checks.append(Check(
            "baseline_dir_is_independent_directory",
            dir_path.is_dir(),
            f"独立目录 {ARTIFACT_DIR} 存在={dir_path.is_dir()}",
            ARTIFACT_DIR))
        in_dir_files = sorted(p.name for p in dir_path.rglob("*") if p.is_file())
        checks.append(Check(
            "baseline_dir_has_multiple_real_files",
            len(in_dir_files) >= 8,
            f"目录内真实文件 {len(in_dir_files)} 个：{in_dir_files[:6]}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        checks.append(Check(
            "baseline_dir_has_entry_script",
            (dir_path / PROGRAM_NAME).is_file(),
            "独立入口脚本 baseline_cli.py 存在",
            f"{ARTIFACT_DIR}/{PROGRAM_NAME}"))
        checks.append(Check(
            "baseline_dir_has_params_and_output",
            (dir_path / PARAMS_NAME).is_file()
            and (dir_path / PREDICTIONS_JSON).is_file(),
            "独立参数与逐条预测输出均在目录内",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        # _index.json 登记的每个哈希都要能被真实重算复现。
        index_ok = True
        listed = set()
        for record in self.index_payload.get("files", []):
            name = str(record.get("file", ""))
            listed.add(name)
            target = dir_path / name
            if not target.is_file():
                index_ok = False
                break
            if io.sha256_file(target) != record.get("sha256"):
                index_ok = False
                break
        checks.append(Check(
            "index_json_hashes_recompute_correctly",
            bool(self.index_payload.get("files")) and index_ok,
            f"_index.json 登记 {self.index_payload.get('count', 0)} 个文件，"
            f"重算哈希一致={index_ok}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        actual_files = {p.name for p in dir_path.rglob("*")
                        if p.is_file() and p.name != INDEX_NAME}
        checks.append(Check(
            "index_json_lists_all_directory_files",
            listed == actual_files and INDEX_NAME in in_dir_files,
            f"清单覆盖 {len(listed)} 个文件 / 实际 {len(actual_files)} 个，"
            f"含 _index.json={INDEX_NAME in in_dir_files}",
            f"{ARTIFACT_DIR}/{INDEX_NAME}"))
        # 逐条预测记录完整性。
        records = list(self.predictions_payload.get("records", []))
        expected_n = len(self.input_payload.samples)
        checks.append(Check(
            "predictions_record_count_matches_input",
            len(records) == expected_n,
            f"逐条预测 {len(records)} 条 / 输入样本 {expected_n} 条",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        rebuilt_records = []
        fields_ok = True
        for raw in records:
            rec = PredictionRecord.from_dict(raw)
            rebuilt_records.append(rec)
            if not rec.fields_complete:
                fields_ok = False
        checks.append(Check(
            "every_prediction_has_full_fields",
            bool(records) and fields_ok,
            "每条记录含 id/期望/预测/是否正确/分数/间隔/log分数/词项/划分",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        checks.append(Check(
            "correct_flag_matches_expected_vs_predicted",
            bool(records) and all(
                r.correct == (r.expected == r.predicted)
                for r in rebuilt_records),
            "correct 字段与 expected==predicted 一致",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        label_set = set(self.input_payload.labels)
        checks.append(Check(
            "predicted_labels_within_allowed_set",
            bool(records) and all(r.predicted in label_set
                                  for r in rebuilt_records),
            "全部预测类别在允许标签集合内",
            f"{ARTIFACT_DIR}/{PARAMS_NAME}"))
        checks.append(Check(
            "prediction_scores_bounded",
            bool(records) and all(0.0 <= r.score <= 1.0
                                  for r in rebuilt_records),
            "逐条置信分数均在 [0,1]",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSON}"))
        # 独立复算：只信 model.json + 每条记录使用的 tokens，重新打分比对。
        recompute_ok = bool(records)
        for raw in records:
            tokens = [str(x) for x in raw.get("tokens", [])]
            try:
                pred, score, margin, log_scores = recompute_prediction(
                    self.model_payload, tokens,
                    self.input_payload.params.tie_break)
            except (KeyError, ValueError, BaselineModelError):
                recompute_ok = False
                break
            if pred != raw.get("predicted"):
                recompute_ok = False
                break
            if abs(float(score) - float(raw.get("score", 0.0))) > 1e-6:
                recompute_ok = False
                break
            if abs(float(margin) - float(raw.get("margin", 0.0))) > 1e-6:
                recompute_ok = False
                break
            emitted_log = raw.get("log_scores", {})
            if set(log_scores) != set(emitted_log) or any(
                    abs(float(log_scores[k]) - float(emitted_log[k])) > 1e-6
                    for k in log_scores):
                recompute_ok = False
                break
        checks.append(Check(
            "predictions_recompute_from_fitted_model",
            recompute_ok,
            "由 model.json 独立复算的预测/分数/间隔/log分数与落盘逐条一致",
            f"{ARTIFACT_DIR}/{MODEL_NAME}"))
        model_obj = FittedModel.from_dict(self.model_payload)
        checks.append(Check(
            "fitted_model_structure_consistent",
            model_obj.is_consistent
            and sorted(model_obj.labels) == sorted(self.input_payload.labels),
            "词表排序、log 概率键、类别集合自洽",
            f"{ARTIFACT_DIR}/{MODEL_NAME}"))
        # 多格式渲染：CSV / JSONL / MD 都要能被标准解析器读回。
        try:
            csv_rows = io.read_csv(dir_path / PREDICTIONS_CSV)
            csv_ok = len(csv_rows) == len(records)
        except (OSError, ValueError):
            csv_ok = False
        checks.append(Check(
            "csv_render_row_count_matches",
            csv_ok,
            f"CSV 行数 {len(csv_rows) if csv_ok else 'NA'} / 记录 {len(records)}",
            f"{ARTIFACT_DIR}/{PREDICTIONS_CSV}"))
        try:
            jsonl_rows = io.read_jsonl(dir_path / PREDICTIONS_JSONL)
            jsonl_ok = len(jsonl_rows) == len(records)
        except (OSError, ValueError):
            jsonl_ok = False
        checks.append(Check(
            "jsonl_render_parseable",
            jsonl_ok,
            f"JSONL 解析记录 {len(jsonl_rows) if jsonl_ok else 'NA'} 条",
            f"{ARTIFACT_DIR}/{PREDICTIONS_JSONL}"))
        try:
            md_text = (dir_path / PREDICTIONS_MD).read_text(encoding="utf-8")
            md_ok = all(str(raw.get("id", "")) in md_text for raw in records)
        except OSError:
            md_ok = False
        checks.append(Check(
            "markdown_render_contains_all_ids",
            bool(records) and md_ok,
            "Markdown 渲染包含全部记录 id",
            f"{ARTIFACT_DIR}/{PREDICTIONS_MD}"))
        # 版本指纹：代码/参数/模型/预测的 SHA-256 真实登记。
        code_hash = io.sha256_file(dir_path / PROGRAM_NAME)
        checks.append(Check(
            "version_fingerprint_code_sha256_matches",
            bool(self.fingerprint_payload)
            and self.fingerprint_payload.get("code_sha256") == code_hash
            and self.fingerprint_payload.get("algorithm") == MODEL_ALGORITHM,
            "版本指纹登记算法/版本/种子及代码 SHA-256，且代码哈希可复算",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))
        checks.append(Check(
            "version_fingerprint_predictions_sha256_matches",
            self.fingerprint_payload.get("predictions_sha256")
            == (self.determinism.run1_sha256 if self.determinism else ""),
            "版本指纹的 predictions_sha256 与确定性复跑哈希一致",
            f"{ARTIFACT_DIR}/{FINGERPRINT_NAME}"))
        # 确定性：两次独立运行字节一致 + --verify 单命令返回 0。
        det = self.determinism
        checks.append(Check(
            "determinism_rerun_byte_identical",
            det is not None and det.byte_identical
            and det.run1_sha256 == det.run2_sha256,
            f"两次运行 SHA-256 一致={det.byte_identical if det else False}",
            ARTIFACT_DETERMINISM))
        checks.append(Check(
            "single_command_verify_returncode_zero",
            det is not None and det.verify_returncode == 0
            and det.verify_reported_sha256 == det.run1_sha256,
            f"--verify rc={det.verify_returncode if det else 'NA'} "
            f"且回报哈希一致",
            ARTIFACT_DETERMINISM))
        # 独立性：目录不与 046 共享文件/代码；046 缺失如实记录。
        ind = self.independence
        checks.append(Check(
            "no_shared_code_with_improved_implementation",
            ind is not None and ind.independent,
            f"046 存在={ind.improved_exists if ind else 'NA'}，"
            f"状态={ind.status if ind else 'NA'}，"
            f"哈希交叉={len(ind.shared_hashes) if ind else 'NA'}，"
            f"非标准库依赖={len(ind.non_stdlib_imports) if ind else 'NA'}",
            ARTIFACT_INDEPENDENCE))
        checks.append(Check(
            "entry_script_dependencies_stdlib_only",
            ind is not None and not ind.non_stdlib_imports
            and not ind.forbidden_references,
            "独立入口脚本仅依赖标准库且不含改进实现引用",
            f"{ARTIFACT_DIR}/{PROGRAM_NAME}"))
        checks.append(Check(
            "baseline_dir_disjoint_from_046_by_hash",
            ind is not None
            and (not ind.improved_exists or not ind.shared_hashes),
            "存在 046 产物时文件哈希集合无交叉；缺失时如实记录未检出",
            ARTIFACT_INDEPENDENCE))
        compile_ok = _source_compiles(BASELINE_PROGRAM)
        checks.append(Check(
            "entry_script_is_valid_python",
            compile_ok,
            "独立入口脚本源码可被 compile() 接受",
            f"{ARTIFACT_DIR}/{PROGRAM_NAME}"))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results)
            and len(self.selftest_results) >= 40,
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step044


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 044 baseline_implementation：独立基线实现与确定性校验")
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
