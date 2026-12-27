# -*- coding: utf-8 -*-
"""步骤 075/100 · baseline_comparison（与已有工作对比，定位本研究位置）。

规格唯一来源：项目根 steps_data.py 的 num=75 记录，本模块不另写一套规格。
    职责  : 与已有工作对比，定位本研究位置
    输入  : 070 + 022 矛盾 + 外部文献（本步另要求研究者录入 075_input.json）
    输出  : 对比表
    产物  : outputs/075_baseline_table.md
    验收  : 同条件对比声明；缺基线时明说「无法比较」而非暗示更优

本模块把「本研究结果 + 若干基线工作记录」转成可复算、可冻结、可逐条复核的
对比判定。真实完成的工作：

    1. 条件可比性判定：在数据集、指标定义、评估口径、样本范围四个维度上，
       对每条基线与本研究做规范化 / 别名归一后的逐维判定；任一维度缺失或
       不一致都不给出数值差，只输出「无法比较」并列出缺哪个维度或哪个维度
       不一致。指标名称单独核对，防止把不同指标当成同一指标比较。
    2. 同条件才计算：只有当四个维度全部可比，才计算 study - baseline 的
       差值、相对差、按指标极性换算的方向差与方向三分类；统计显著性需要
       两边都提供离散度与样本数，缺任一项即如实标注不可检验，不臆造概率。
    3. 缺基线闭环：基线列表为空、基线缺指标值、或缺任一比较条件时，
       生成明确的「无法比较」条目并给出机器可读原因码，绝不输出方向性或
       优劣性措辞；另有一次专门的缺基线探针写入核验产物，供验收断言读取。
    4. 独立第二遍重算：用产物里的原始记录重新走一遍判定内核，与产物里的
       状态、差值、概率逐条比对；逐条记录串成 SHA-256 哈希链。
    5. 多格式渲染：主产物 Markdown 对比表 + 结构化 JSON + 可比性矩阵 +
       逐条判定 JSONL + 自测记录 + 核验记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者写研究定位或优劣判断，不把格式合法性夸大为学术评价；
    * 不在正文里写死任何指标值、概率、样本数或方向性措辞，全部来自输入；
    * 不把合成自检材料当科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把编号不小于本步的步骤当作上游读取（如实记为不可引用）；
    * 缺输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 075_baseline_comparison/s075_baseline_comparison.py --self-test
    python 075_baseline_comparison/s075_baseline_comparison.py --selftest
    python -m research_agent run 075 --selftest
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
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（075_baseline_comparison/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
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
# 0. 常量、编译期正则与允许的方法学枚举（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 75
SLUG = "baseline_comparison"

INPUT_NAME = "075_input"

ARTIFACT_MAIN = "075_baseline_table.md"
ARTIFACT_JSON = "075_comparison.json"
ARTIFACT_MATRIX = "075_comparability_matrix.json"
ARTIFACT_VERDICTS_JSONL = "075_verdicts.jsonl"
ARTIFACT_SELFTEST = "075_self_test.json"
ARTIFACT_VERIFICATION = "075_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 四个同条件比较维度，顺序固定并写入矩阵表头与报告。
COMPARISON_DIMENSIONS = (
    "dataset",
    "metric_definition",
    "evaluation_protocol",
    "sample_scope",
)

DIMENSION_LABELS = {
    "dataset": "数据集",
    "metric_definition": "指标定义",
    "evaluation_protocol": "评估口径",
    "sample_scope": "样本范围",
}

# 指标极性是方法学元数据，描述指标数值增大的方向含义，不是任何研究判定。
POLARITY_VALUES = frozenset({
    "positive_polarity", "negative_polarity", "neutral_polarity",
})

# 工作记录角色。
ROLE_VALUES = frozenset({"study", "baseline"})

DEFAULT_THRESHOLDS: dict[str, float | int] = {
    "alpha": 0.05,
    "direction_epsilon": 1e-9,
    "min_sample_count_for_test": 2,
}

# 可选上游交叉引用的目标：本步规格输入列出 070 与 022；两者编号均小于 75。
DEFAULT_UPSTREAM_TARGETS = (70, 22)

# 判定状态枚举（机器可读；不携带任何优劣含义）。
STATUS_COMPARABLE = "comparable_same_conditions"
STATUS_MISSING_BASELINE = "incomparable_missing_baseline"
STATUS_MISSING_CONDITION = "incomparable_missing_condition"
STATUS_MISMATCH = "incomparable_condition_mismatch"
STATUS_VALUES = (
    STATUS_COMPARABLE,
    STATUS_MISSING_BASELINE,
    STATUS_MISSING_CONDITION,
    STATUS_MISMATCH,
)

# 条件值缺失记号：规范化前命中即视为该条件未提供。
MISSING_TOKENS = frozenset({
    "", "-", "--", "n/a", "na", "none", "null", "nan", "unknown",
    "unspecified", "not provided", "不详", "未注明", "未提供", "缺失",
})

CONDITION_SEPARATOR_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")
WORK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
NUMERIC_TOKEN_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

JSONL_FIELDS = (
    "record_type", "baseline_id", "status", "comparable",
    "missing_conditions", "mismatched_dimensions", "metric_delta",
    "direction", "p_two_sided", "note", "record_hash",
)

MATRIX_JSON_KEYS = ("dimensions", "rows", "comparable_count",
                    "incomparable_count", "basis")

REPORT_SECTIONS = (
    "规格与验收标准",
    "判定口径",
    "本研究结果",
    "同条件对比声明",
    "无法比较条目及原因",
    "条件可比性矩阵",
    "逐条判定明细",
    "独立重算与哈希链",
    "可选上游交叉引用",
    "数据血缘与声明",
)

# 禁止在对比产物中出现的方向性措辞片段；只在验收断言中作为模式使用，
# 渲染函数本身不生成这些片段。
DIRECTIONAL_CLAIM_FRAGMENTS = ("优于", "更优", "领先于", "胜出")


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「输入材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class BaselineInputError(ValueError):
    """075_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class WorkRecordError(ValueError):
    """工作记录字段非法：编号、角色、极性、数值或条件字段不合规。"""


class AliasTableError(ValueError):
    """条件别名表结构不合法，无法用于可比性归一。"""


class ComparabilityError(RuntimeError):
    """可比性判定内核内部不一致，属于程序错误。"""


class MatrixInconsistencyError(RuntimeError):
    """可比性矩阵与逐条判定结果不一致，属于程序错误。"""


class RecomputeMismatchError(RuntimeError):
    """独立第二遍重算与首次结果不一致，属于程序错误。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


def _as_optional_float(raw: Any) -> float | None:
    """把 JSON 可表示的值转为有限浮点或 None；非有限值一律记为 None。"""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _as_optional_int(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


@dataclass
class WorkRecord:
    """一条工作记录：本研究结果或一条基线。

    四个比较维度取自输入，程序不提供任何默认数据集 / 指标 / 口径；缺字段
    一律由 ``validate`` 或可比性内核显式记为缺失，绝不臆造条件使两侧相等。
    """

    work_id: str
    role: str = "baseline"
    metric_name: str = ""
    metric_value: float | None = None
    metric_polarity: str = "neutral_polarity"
    dispersion: float | None = None
    sample_count: int | None = None
    dataset: str = ""
    metric_definition: str = ""
    evaluation_protocol: str = ""
    sample_scope: str = ""
    source_ref: str = ""
    extra_conditions: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "work_id": self.work_id,
            "role": self.role,
            "metric_name": self.metric_name,
            "metric_value": self.metric_value,
            "metric_polarity": self.metric_polarity,
            "dispersion": self.dispersion,
            "sample_count": self.sample_count,
            "dataset": self.dataset,
            "metric_definition": self.metric_definition,
            "evaluation_protocol": self.evaluation_protocol,
            "sample_scope": self.sample_scope,
            "source_ref": self.source_ref,
            "extra_conditions": dict(self.extra_conditions),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WorkRecord":
        raw_extra = payload.get("extra_conditions", {})
        extra = dict(raw_extra) if isinstance(raw_extra, Mapping) else {}
        return cls(
            work_id=str(payload.get("work_id", "")),
            role=str(payload.get("role", "baseline")),
            metric_name=str(payload.get("metric_name", "")),
            metric_value=_as_optional_float(payload.get("metric_value")),
            metric_polarity=str(payload.get("metric_polarity",
                                            "neutral_polarity")),
            dispersion=_as_optional_float(payload.get("dispersion")),
            sample_count=_as_optional_int(payload.get("sample_count")),
            dataset=str(payload.get("dataset") or ""),
            metric_definition=str(payload.get("metric_definition") or ""),
            evaluation_protocol=str(payload.get("evaluation_protocol") or ""),
            sample_scope=str(payload.get("sample_scope") or ""),
            source_ref=str(payload.get("source_ref", "")),
            extra_conditions={str(k): str(v) for k, v in extra.items()},
        )

    def condition_value(self, dimension: str) -> str:
        if dimension == "metric_definition":
            return self.metric_definition
        if dimension == "evaluation_protocol":
            return self.evaluation_protocol
        if dimension == "sample_scope":
            return self.sample_scope
        if dimension == "dataset":
            return self.dataset
        return ""

    def has_test_inputs(self, *, min_samples: int) -> bool:
        return (self.dispersion is not None and self.dispersion > 0.0
                and self.sample_count is not None
                and self.sample_count >= int(min_samples))


@dataclass
class ConditionCheck:
    """单个维度上的可比性判定记录。"""

    dimension: str
    study_raw: str
    baseline_raw: str
    study_canonical: str
    baseline_canonical: str
    comparable: bool
    status: str
    reason: str
    alias_applied: bool = False
    near_match: bool = False
    edit_distance: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "study_raw": self.study_raw,
            "baseline_raw": self.baseline_raw,
            "study_canonical": self.study_canonical,
            "baseline_canonical": self.baseline_canonical,
            "comparable": bool(self.comparable),
            "status": self.status,
            "reason": self.reason,
            "alias_applied": bool(self.alias_applied),
            "near_match": bool(self.near_match),
            "edit_distance": int(self.edit_distance),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionCheck":
        return cls(
            dimension=str(payload.get("dimension", "")),
            study_raw=str(payload.get("study_raw", "")),
            baseline_raw=str(payload.get("baseline_raw", "")),
            study_canonical=str(payload.get("study_canonical", "")),
            baseline_canonical=str(payload.get("baseline_canonical", "")),
            comparable=bool(payload.get("comparable", False)),
            status=str(payload.get("status", "")),
            reason=str(payload.get("reason", "")),
            alias_applied=bool(payload.get("alias_applied", False)),
            near_match=bool(payload.get("near_match", False)),
            edit_distance=int(payload.get("edit_distance", 0)),
        )


@dataclass
class ComparisonVerdict:
    """一条基线与本研究的可比性判定与（仅在可比时的）数值差。"""

    baseline_id: str
    status: str
    comparable: bool
    checks: list[ConditionCheck] = field(default_factory=list)
    missing_conditions: list[str] = field(default_factory=list)
    mismatched_dimensions: list[str] = field(default_factory=list)
    metric_delta: float | None = None
    relative_delta: float | None = None
    oriented_delta: float | None = None
    direction: str = "not_computed"
    significance_testable: bool = False
    significance_detail: str = ""
    z_stat: float | None = None
    p_two_sided: float | None = None
    alpha: float = 0.05
    note: str = ""
    study_id: str = ""
    prev_hash: str = ""
    record_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_id": self.baseline_id,
            "status": self.status,
            "comparable": bool(self.comparable),
            "checks": [c.to_dict() for c in self.checks],
            "missing_conditions": list(self.missing_conditions),
            "mismatched_dimensions": list(self.mismatched_dimensions),
            "metric_delta": self.metric_delta,
            "relative_delta": self.relative_delta,
            "oriented_delta": self.oriented_delta,
            "direction": self.direction,
            "significance_testable": bool(self.significance_testable),
            "significance_detail": self.significance_detail,
            "z_stat": self.z_stat,
            "p_two_sided": self.p_two_sided,
            "alpha": float(self.alpha),
            "note": self.note,
            "study_id": self.study_id,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ComparisonVerdict":
        raw_checks = payload.get("checks", [])
        checks = [ConditionCheck.from_dict(c) for c in raw_checks
                  if isinstance(c, Mapping)]
        return cls(
            baseline_id=str(payload.get("baseline_id", "")),
            status=str(payload.get("status", "")),
            comparable=bool(payload.get("comparable", False)),
            checks=checks,
            missing_conditions=[str(x) for x in
                                payload.get("missing_conditions", [])],
            mismatched_dimensions=[str(x) for x in
                                   payload.get("mismatched_dimensions", [])],
            metric_delta=_as_optional_float(payload.get("metric_delta")),
            relative_delta=_as_optional_float(payload.get("relative_delta")),
            oriented_delta=_as_optional_float(payload.get("oriented_delta")),
            direction=str(payload.get("direction", "not_computed")),
            significance_testable=bool(payload.get("significance_testable", False)),
            significance_detail=str(payload.get("significance_detail", "")),
            z_stat=_as_optional_float(payload.get("z_stat")),
            p_two_sided=_as_optional_float(payload.get("p_two_sided")),
            alpha=float(payload.get("alpha", 0.05)),
            note=str(payload.get("note", "")),
            study_id=str(payload.get("study_id", "")),
            prev_hash=str(payload.get("prev_hash", "")),
            record_hash=str(payload.get("record_hash", "")),
        )

    def comparable_core(self) -> dict[str, Any]:
        """用于重算比对的稳定核心，不含哈希与展示字段。"""
        return {
            "baseline_id": self.baseline_id,
            "status": self.status,
            "comparable": bool(self.comparable),
            "missing_conditions": list(self.missing_conditions),
            "mismatched_dimensions": list(self.mismatched_dimensions),
            "metric_delta": self.metric_delta,
            "relative_delta": self.relative_delta,
            "oriented_delta": self.oriented_delta,
            "direction": self.direction,
            "significance_testable": bool(self.significance_testable),
            "z_stat": self.z_stat,
            "p_two_sided": self.p_two_sided,
        }


@dataclass
class MatrixRow:
    """条件可比性矩阵的一行。"""

    baseline_id: str
    cells: dict[str, bool] = field(default_factory=dict)
    overall: bool = False
    status: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_id": str(self.baseline_id),
            "cells": dict(self.cells),
            "overall": bool(self.overall),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MatrixRow":
        raw_cells = payload.get("cells", {})
        cells = {str(k): bool(v) for k, v in raw_cells.items()
                 if isinstance(k, str)} if isinstance(raw_cells, Mapping) else {}
        return cls(
            baseline_id=str(payload.get("baseline_id", "")),
            cells=cells,
            overall=bool(payload.get("overall", False)),
            status=str(payload.get("status", "")),
        )


@dataclass
class AnalysisBundle:
    """一次对比分析的完整纯数据结果（无文件 IO、无网络状态）。"""

    study: WorkRecord
    baselines: list[WorkRecord]
    verdicts: list[ComparisonVerdict]
    matrix: list[MatrixRow]
    config: dict[str, Any]
    aliases: dict[str, list[list[str]]]
    recompute_check: dict[str, Any]
    chain_check: dict[str, Any]
    missing_baseline: bool
    synthetic: bool
    notice: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "study": self.study.to_dict(),
            "baselines": [b.to_dict() for b in self.baselines],
            "verdicts": [v.to_dict() for v in self.verdicts],
            "matrix": [r.to_dict() for r in self.matrix],
            "config": dict(self.config),
            "aliases": {k: [list(pair) for pair in pairs]
                        for k, pairs in self.aliases.items()},
            "recompute_check": dict(self.recompute_check),
            "chain_check": dict(self.chain_check),
            "missing_baseline": bool(self.missing_baseline),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnalysisBundle":
        study = WorkRecord.from_dict(payload.get("study", {}))
        baselines = [WorkRecord.from_dict(b)
                     for b in payload.get("baselines", []) if isinstance(b, Mapping)]
        verdicts = [ComparisonVerdict.from_dict(v)
                    for v in payload.get("verdicts", []) if isinstance(v, Mapping)]
        matrix = [MatrixRow.from_dict(r)
                  for r in payload.get("matrix", []) if isinstance(r, Mapping)]
        raw_aliases = payload.get("aliases", {})
        aliases: dict[str, list[list[str]]] = {}
        if isinstance(raw_aliases, Mapping):
            for key, pairs in raw_aliases.items():
                if isinstance(pairs, list):
                    aliases[str(key)] = [
                        [str(x) for x in pair]
                        for pair in pairs if isinstance(pair, (list, tuple))
                    ]
        return cls(
            study=study,
            baselines=baselines,
            verdicts=verdicts,
            matrix=matrix,
            config=dict(payload.get("config", {})),
            aliases=aliases,
            recompute_check=dict(payload.get("recompute_check", {})),
            chain_check=dict(payload.get("chain_check", {})),
            missing_baseline=bool(payload.get("missing_baseline", False)),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、确定性序列化与小型数值内核（全部本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意空白折叠为单个空格并去两端空白。"""
    return " ".join(str(text).split())


def normalize_condition_text(raw: Any) -> str:
    """条件值规范化：NFKC、小写、去缺失记号、去分隔符号。

    该函数只做书写层面的归一（大小写、全半角、连字符、空白等），不引入
    任何学科语义；语义等价只能通过输入显式提供的别名表声明。
    """
    if raw is None:
        return ""
    text = normalize_whitespace(str(raw))
    lowered = text.lower()
    if lowered in MISSING_TOKENS:
        return ""
    folded = unicodedata.normalize("NFKC", lowered)
    folded = folded.strip()
    if folded in MISSING_TOKENS:
        return ""
    compact = CONDITION_SEPARATOR_RE.sub("", folded)
    return compact if compact not in MISSING_TOKENS else ""


def canonical_json(obj: Any) -> str:
    """固定键序、固定分隔符的确定性 JSON 字符串（用于哈希，不用于展示）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(str(x) for x in value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可规范化序列化的类型: {type(value).__name__}")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def is_sha256_hex(text: str) -> bool:
    return bool(SHA256_HEX_PATTERN.match(str(text)))


def levenshtein(left: str, right: str) -> int:
    """标准 Levenshtein 编辑距离；双缓冲 DP，空间 O(min(len))。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(b) > len(a):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        current = [i]
        for j, char_b in enumerate(b, 1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (0 if char_a == char_b else 1)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def normal_cdf(z: float) -> float:
    """标准正态分布函数，使用 math.erfc 求补以避免尾部相消误差。"""
    return 0.5 * math.erfc(-float(z) / math.sqrt(2.0))


def two_sided_normal_p(z: float) -> float:
    """双侧正态尾概率；对 z=1.96 应约为 0.04999579。"""
    return math.erfc(abs(float(z)) / math.sqrt(2.0))


def direction_of(value: float, epsilon: float) -> str:
    """数值差的三分类；阈值由配置给出，程序不赋予任何优劣含义。"""
    if abs(float(value)) <= float(epsilon):
        return "zero"
    return "positive" if value > 0 else "negative"


def parse_metric_value(raw: Any) -> float | None:
    """解析指标数值：有限数字原样、带百分号的字符串按比例折算。

    百分号折算只处理书写格式，不代表指标定义可比；定义可比仍由四个
    条件维度与指标名称核对决定。
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return value if math.isfinite(value) else None
    text = normalize_whitespace(str(raw))
    if NUMERIC_TOKEN_RE.match(text):
        value = float(text)
        return value if math.isfinite(value) else None
    if text.endswith("%"):
        stem = text[:-1].strip()
        if NUMERIC_TOKEN_RE.match(stem):
            value = float(stem) / 100.0
            return value if math.isfinite(value) else None
    return None


def relative_delta_of(delta: float | None, baseline_value: float | None) \
        -> float | None:
    if delta is None or baseline_value is None or baseline_value == 0:
        return None
    value = float(delta) / abs(float(baseline_value))
    return value if math.isfinite(value) else None


def oriented_delta_of(delta: float | None, polarity: str) -> float | None:
    """按指标极性把差值换算为统一方向的量；不写作任何优劣措辞。"""
    if delta is None:
        return None
    value = float(delta)
    if polarity == "negative_polarity":
        return -value
    return value


def rounded_floats(obj: Any, *, digits: int = 12) -> Any:
    """递归四舍五入浮点，消除跨语言序列化造成的哈希抖动。"""
    if isinstance(obj, float):
        return round(obj, digits) if math.isfinite(obj) else None
    if isinstance(obj, Mapping):
        return {str(k): rounded_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [rounded_floats(v, digits=digits) for v in obj]
    return obj


def build_alias_index(raw_aliases: Any) -> dict[str, dict[str, str]]:
    """把输入别名表编译成 ``维度 -> {规范别名: 规范值}`` 索引。

    别名表必须显式来自输入；程序不内置任何数据集或指标的等价关系。
    """
    if raw_aliases is None:
        return {}
    if not isinstance(raw_aliases, Mapping):
        raise AliasTableError("aliases 必须是对象")
    index: dict[str, dict[str, str]] = {}
    for dimension, pairs in raw_aliases.items():
        dim = str(dimension)
        if dim not in COMPARISON_DIMENSIONS:
            raise AliasTableError(f"别名表出现未知维度 {dim!r}")
        if not isinstance(pairs, list):
            raise AliasTableError(f"维度 {dim} 的别名必须是列表")
        bucket: dict[str, str] = {}
        for pair in pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise AliasTableError(f"维度 {dim} 的别名项必须是长度为 2 的数组")
            alias = normalize_condition_text(pair[0])
            target = normalize_condition_text(pair[1])
            if not alias or not target:
                raise AliasTableError(f"维度 {dim} 的别名项含空值")
            bucket[alias] = target
        index[dim] = bucket
    return index


def canonicalize_condition(token: str, dimension: str,
                           alias_index: Mapping[str, Mapping[str, str]]) \
        -> tuple[str, bool]:
    """沿输入别名链归一；返回 (规范记号, 是否用到别名)。防止别名成环。"""
    current = normalize_condition_text(token)
    if not current:
        return "", False
    mapping = alias_index.get(dimension, {})
    used = False
    seen: set[str] = set()
    while current in mapping and current not in seen:
        seen.add(current)
        target = normalize_condition_text(mapping[current])
        if not target or target == current:
            break
        current = target
        used = True
    return current, used


def config_from_payload(payload_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置，不读框架状态（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_THRESHOLDS)
    if isinstance(payload_thresholds, Mapping):
        for key in DEFAULT_THRESHOLDS:
            if key in payload_thresholds:
                config[key] = payload_thresholds[key]
    config["alpha"] = float(config["alpha"])
    config["direction_epsilon"] = float(config["direction_epsilon"])
    config["min_sample_count_for_test"] = int(config["min_sample_count_for_test"])
    if not (0.0 < config["alpha"] < 1.0):
        raise BaselineInputError("alpha 必须位于 (0,1)")
    if config["direction_epsilon"] < 0.0:
        raise BaselineInputError("direction_epsilon 不能为负")
    if config["min_sample_count_for_test"] < 1:
        raise BaselineInputError("min_sample_count_for_test 至少为 1")
    return config


def effective_config(ctx: Any, payload_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = config_from_payload(payload_thresholds)
    overrides = {
        "alpha": ctx.config_value("baseline_alpha", None),
        "direction_epsilon": ctx.config_value("baseline_direction_epsilon", None),
        "min_sample_count_for_test": ctx.config_value(
            "baseline_min_sample_count_for_test", None),
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
    config["alpha"] = float(config["alpha"])
    config["direction_epsilon"] = float(config["direction_epsilon"])
    config["min_sample_count_for_test"] = int(config["min_sample_count_for_test"])
    if not (0.0 < config["alpha"] < 1.0):
        raise BaselineInputError("alpha 必须位于 (0,1)")
    if config["direction_epsilon"] < 0.0:
        raise BaselineInputError("direction_epsilon 不能为负")
    if config["min_sample_count_for_test"] < 1:
        raise BaselineInputError("min_sample_count_for_test 至少为 1")
    return config


def validate_work_record(record: WorkRecord, *, index: int,
                         where: str) -> None:
    """校验一条工作记录的结构；缺条件不在此报错，交由可比性内核显式处理。"""
    if not WORK_ID_PATTERN.match(record.work_id):
        raise WorkRecordError(f"{where} 第 {index + 1} 条 work_id 非法："
                              f"{record.work_id!r}")
    if record.role not in ROLE_VALUES:
        raise WorkRecordError(f"{where} 第 {index + 1} 条 role 非法："
                              f"{record.role!r}")
    if record.metric_polarity not in POLARITY_VALUES:
        raise WorkRecordError(f"{where} 第 {index + 1} 条极性非法："
                              f"{record.metric_polarity!r}")
    if record.dispersion is not None and record.dispersion < 0.0:
        raise WorkRecordError(f"{where} 第 {index + 1} 条离散度为负")
    if record.sample_count is not None and record.sample_count < 0:
        raise WorkRecordError(f"{where} 第 {index + 1} 条样本数为负")
    if any(not isinstance(v, str) for v in record.extra_conditions.values()):
        raise WorkRecordError(f"{where} 第 {index + 1} 条附加条件含非字符串值")


def build_work_records(raw: Any, *, where: str, expected_role: str) \
        -> list[WorkRecord]:
    if not isinstance(raw, list):
        raise BaselineInputError(f"{where} 必须是列表")
    records: list[WorkRecord] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise BaselineInputError(f"{where} 第 {index + 1} 条不是对象")
        record = WorkRecord.from_dict(item)
        validate_work_record(record, index=index, where=where)
        records.append(record)
    if expected_role == "study" and len(records) != 1:
        raise BaselineInputError(f"{where} 必须恰好一条本研究结果，实得 {len(records)}")
    ids = [r.work_id for r in records]
    if len(set(ids)) != len(ids):
        raise BaselineInputError(f"{where} 的 work_id 重复")
    return records


# ---------------------------------------------------------------------------
# 4. 核心算法：同条件可比判定 → 只在可比时计算差值/方向/显著性
# ---------------------------------------------------------------------------


def _dimension_check(dimension: str, study: WorkRecord, baseline: WorkRecord,
                     aliases: Mapping[str, Mapping[str, str]]) -> ConditionCheck:
    """对单一维度做「缺 / 不等 / 相等」三分类。

    只有书写规范化 + 输入别名归一后完全相等才判可比；编辑距离只作为
    「疑似书写接近」提示，绝不用来放宽可比条件。
    """
    study_raw = study.condition_value(dimension)
    baseline_raw = baseline.condition_value(dimension)
    study_norm = normalize_condition_text(study_raw)
    baseline_norm = normalize_condition_text(baseline_raw)
    study_can, applied_s = canonicalize_condition(study_norm, dimension, aliases)
    baseline_can, applied_b = canonicalize_condition(baseline_norm, dimension, aliases)
    applied = bool(applied_s or applied_b)
    distance = levenshtein(study_can, baseline_can)
    near = distance > 0 and distance <= max(1, min(len(study_can),
                                                   len(baseline_can)) // 4)

    if not study_norm:
        return ConditionCheck(
            dimension=dimension, study_raw=study_raw, baseline_raw=baseline_raw,
            study_canonical=study_can, baseline_canonical=baseline_can,
            comparable=False, status="condition_missing_study",
            reason="study_condition_missing:" + dimension,
            alias_applied=applied, near_match=near, edit_distance=distance,
        )
    if not baseline_norm:
        return ConditionCheck(
            dimension=dimension, study_raw=study_raw, baseline_raw=baseline_raw,
            study_canonical=study_can, baseline_canonical=baseline_can,
            comparable=False, status="condition_missing_baseline",
            reason="baseline_condition_missing:" + dimension,
            alias_applied=applied, near_match=near, edit_distance=distance,
        )

    # 指标名称单独核对：即便两段指标定义文本相同，名称不同也不可比。
    if dimension == "metric_definition":
        study_metric = normalize_condition_text(study.metric_name)
        baseline_metric = normalize_condition_text(baseline.metric_name)
        if not study_metric:
            return ConditionCheck(
                dimension=dimension, study_raw=study_raw,
                baseline_raw=baseline_raw, study_canonical=study_can,
                baseline_canonical=baseline_can, comparable=False,
                status="metric_name_missing",
                reason="study_metric_name_missing",
                alias_applied=applied, near_match=near, edit_distance=distance,
            )
        if not baseline_metric:
            return ConditionCheck(
                dimension=dimension, study_raw=study_raw,
                baseline_raw=baseline_raw, study_canonical=study_can,
                baseline_canonical=baseline_can, comparable=False,
                status="metric_name_missing",
                reason="baseline_metric_name_missing",
                alias_applied=applied, near_match=near, edit_distance=distance,
            )
        if study_metric != baseline_metric:
            return ConditionCheck(
                dimension=dimension, study_raw=study_raw,
                baseline_raw=baseline_raw, study_canonical=study_can,
                baseline_canonical=baseline_can, comparable=False,
                status="metric_name_mismatch",
                reason="metric_name_mismatch",
                alias_applied=applied, near_match=near,
                edit_distance=levenshtein(study_metric, baseline_metric),
            )

    if study_can == baseline_can:
        return ConditionCheck(
            dimension=dimension, study_raw=study_raw, baseline_raw=baseline_raw,
            study_canonical=study_can, baseline_canonical=baseline_can,
            comparable=True, status="condition_equal",
            reason="condition_equal_via_alias" if applied
                   else "condition_equal_after_normalization",
            alias_applied=applied, near_match=False, edit_distance=0,
        )
    return ConditionCheck(
        dimension=dimension, study_raw=study_raw, baseline_raw=baseline_raw,
        study_canonical=study_can, baseline_canonical=baseline_can,
        comparable=False, status="condition_mismatch",
        reason="condition_mismatch:" + dimension,
        alias_applied=applied, near_match=near, edit_distance=distance,
    )


def check_all_dimensions(study: WorkRecord, baseline: WorkRecord,
                         aliases: Mapping[str, Mapping[str, str]]) \
        -> list[ConditionCheck]:
    """按固定顺序返回四个维度的判定；顺序即矩阵列顺序。"""
    return [_dimension_check(dim, study, baseline, aliases)
            for dim in COMPARISON_DIMENSIONS]


def standard_error_pair(study: WorkRecord, baseline: WorkRecord, *,
                        min_samples: int) -> float | None:
    """两组独立观测的差值标准误；缺离散度或样本数时返回 None，不臆造。"""
    if not study.has_test_inputs(min_samples=min_samples):
        return None
    if not baseline.has_test_inputs(min_samples=min_samples):
        return None
    assert study.dispersion is not None and baseline.dispersion is not None
    assert study.sample_count is not None and baseline.sample_count is not None
    variance = (study.dispersion ** 2 / study.sample_count
                + baseline.dispersion ** 2 / baseline.sample_count)
    if not math.isfinite(variance) or variance <= 0.0:
        return None
    return math.sqrt(variance)


def verdict_note(verdict: ComparisonVerdict) -> str:
    """由判定结构生成唯一措辞：可比才写差值，不可比必写「无法比较」。"""
    labels = [DIMENSION_LABELS.get(d, d) for d in verdict.missing_conditions]
    bad = [DIMENSION_LABELS.get(d, d) for d in verdict.mismatched_dimensions]
    if verdict.status == STATUS_MISSING_BASELINE:
        return ("无法比较：缺基线记录或基线无可比指标值"
                + ("（缺 " + "、".join(labels) + "）" if labels else "")
                + "；不计算差值与方向")
    if verdict.status == STATUS_MISSING_CONDITION:
        return ("无法比较：缺比较条件 " + "、".join(labels)
                + "；不计算差值与方向")
    if verdict.status == STATUS_MISMATCH:
        return ("无法比较：比较条件不一致 " + "、".join(bad)
                + "；不计算差值与方向")
    if verdict.status == STATUS_COMPARABLE:
        detail = ("显著性不可检验：" + verdict.significance_detail
                  if not verdict.significance_testable
                  else "显著性已按两侧离散度与样本数计算")
        return ("同条件可比（数据集、指标定义、评估口径、样本范围均一致）："
                f"差值 {verdict.metric_delta:.6g}，方向 {verdict.direction}，{detail}")
    raise ComparabilityError(f"未知判定状态 {verdict.status!r}")


def verdict_hash(prev_hash: str, verdict: ComparisonVerdict) -> str:
    payload = rounded_floats({
        "prev_hash": prev_hash,
        "core": verdict.comparable_core(),
    })
    return sha256_obj(payload)


def build_verdict(study: WorkRecord, baseline: WorkRecord | None,
                  aliases: Mapping[str, Mapping[str, str]],
                  config: Mapping[str, Any], *, prev_hash: str = "") \
        -> ComparisonVerdict:
    """纯函数：一条判定。缺基线 / 缺条件 / 条件不一致三分支互不混淆。"""
    alpha = float(config.get("alpha", 0.05))
    epsilon = float(config.get("direction_epsilon", 1e-9))
    min_samples = int(config.get("min_sample_count_for_test", 2))
    baseline_id = baseline.work_id if baseline is not None else ""

    if baseline is None:
        verdict = ComparisonVerdict(
            baseline_id=baseline_id, study_id=study.work_id,
            status=STATUS_MISSING_BASELINE, comparable=False,
            missing_conditions=["baseline_record"], alpha=alpha,
        )
    elif baseline.metric_value is None:
        verdict = ComparisonVerdict(
            baseline_id=baseline_id, study_id=study.work_id,
            status=STATUS_MISSING_BASELINE, comparable=False,
            missing_conditions=["baseline_metric_value"], alpha=alpha,
        )
    else:
        checks = check_all_dimensions(study, baseline, aliases)
        missing = sorted({c.dimension for c in checks
                          if c.status in ("condition_missing_study",
                                          "condition_missing_baseline",
                                          "metric_name_missing")})
        mismatched = sorted({c.dimension for c in checks
                             if not c.comparable and c.dimension not in missing})
        verdict = ComparisonVerdict(
            baseline_id=baseline_id, study_id=study.work_id,
            status=(STATUS_MISSING_CONDITION if missing else
                    STATUS_MISMATCH if mismatched else STATUS_COMPARABLE),
            comparable=not missing and not mismatched,
            checks=checks, missing_conditions=missing,
            mismatched_dimensions=mismatched, alpha=alpha,
        )
        if verdict.comparable:
            assert study.metric_value is not None
            delta = float(study.metric_value) - float(baseline.metric_value)
            verdict.metric_delta = delta
            verdict.relative_delta = relative_delta_of(delta, baseline.metric_value)
            verdict.oriented_delta = oriented_delta_of(delta,
                                                       study.metric_polarity)
            verdict.direction = direction_of(delta, epsilon)
            stderr = standard_error_pair(study, baseline,
                                         min_samples=min_samples)
            if stderr is None:
                verdict.significance_detail = (
                    "两侧离散度或样本数不足，未做统计检验")
            else:
                z = abs(delta) / stderr
                verdict.z_stat = z
                verdict.p_two_sided = two_sided_normal_p(z)
                verdict.significance_testable = True
                verdict.significance_detail = (
                    f"z={z:.6g}，双侧尾概率 {verdict.p_two_sided:.6g}，"
                    f"alpha={alpha:.6g}")

    verdict.note = verdict_note(verdict)
    verdict.prev_hash = prev_hash
    verdict.record_hash = verdict_hash(prev_hash, verdict)
    return verdict


def build_matrix_rows(verdicts: Sequence[ComparisonVerdict]) -> list[MatrixRow]:
    """把逐条判定投影成「基线 × 四维度」的可比性矩阵。"""
    rows: list[MatrixRow] = []
    for verdict in verdicts:
        cells = {c.dimension: bool(c.comparable) for c in verdict.checks}
        for dim in COMPARISON_DIMENSIONS:
            cells.setdefault(dim, False)
        rows.append(MatrixRow(
            baseline_id=verdict.baseline_id,
            cells={dim: bool(cells[dim]) for dim in COMPARISON_DIMENSIONS},
            overall=bool(verdict.comparable),
            status=verdict.status,
        ))
    return rows


def verify_hash_chain(verdicts: Sequence[ComparisonVerdict],
                      genesis: str) -> dict[str, Any]:
    """逐条核对 prev_hash / record_hash，链头必须等于分析指纹。"""
    mismatches: list[str] = []
    expected_prev = genesis
    for index, verdict in enumerate(verdicts):
        if verdict.prev_hash != expected_prev:
            mismatches.append(f"第 {index + 1} 条 prev_hash 不连续")
        expected = verdict_hash(expected_prev, verdict)
        if verdict.record_hash != expected:
            mismatches.append(f"第 {index + 1} 条 record_hash 重算不一致")
        expected_prev = verdict.record_hash
    return {
        "ok": not mismatches and bool(verdicts),
        "checked": len(verdicts),
        "genesis": genesis,
        "head": expected_prev,
        "mismatches": mismatches,
    }


def recompute_verdicts(study: WorkRecord, baselines: Sequence[WorkRecord],
                       aliases: Mapping[str, Mapping[str, str]],
                       config: Mapping[str, Any], *, genesis: str,
                       reference: Sequence[ComparisonVerdict] | None = None) \
        -> dict[str, Any]:
    """独立第二遍：从原始记录重新构造全部判定，逐字段与第一遍比对。"""
    targets: list[WorkRecord | None] = list(baselines) if baselines else [None]
    fresh: list[ComparisonVerdict] = []
    prev = genesis
    for target in targets:
        verdict = build_verdict(study, target, aliases, config, prev_hash=prev)
        fresh.append(verdict)
        prev = verdict.record_hash
    mismatches: list[str] = []
    if len(fresh) != len(baselines or [None]):
        mismatches.append("重算条数不一致")
    for index, (left, right) in enumerate(zip(fresh, baselines or [None])):
        expected_id = right.work_id if right is not None else ""
        if left.baseline_id != expected_id:
            mismatches.append(f"第 {index + 1} 条编号不一致")
    if reference is not None:
        if len(reference) != len(fresh):
            mismatches.append("重算与第一遍条数不一致")
        for index, (first, second) in enumerate(zip(reference, fresh)):
            a = rounded_floats(first.comparable_core())
            b = rounded_floats(second.comparable_core())
            if a != b:
                mismatches.append(f"第 {index + 1} 条判定核心不一致")
            if first.record_hash != second.record_hash:
                mismatches.append(f"第 {index + 1} 条哈希不一致")
    return {
        "ok": not mismatches,
        "checked": len(fresh),
        "mismatches": mismatches,
        "verdicts": [v.to_dict() for v in fresh],
    }


def summarize_verdicts(verdicts: Sequence[ComparisonVerdict]) -> dict[str, Any]:
    """汇总判定数量；同条件数量只统计真正可比且已给出差值的条目。"""
    comparable = [v for v in verdicts if v.comparable]
    return {
        "baseline_records": sum(1 for v in verdicts if v.baseline_id),
        "total": len(verdicts),
        "comparable_count": len(comparable),
        "incomparable_count": len(verdicts) - len(comparable),
        "missing_baseline_count": sum(
            1 for v in verdicts if v.status == STATUS_MISSING_BASELINE),
        "missing_condition_count": sum(
            1 for v in verdicts if v.status == STATUS_MISSING_CONDITION),
        "mismatch_count": sum(
            1 for v in verdicts if v.status == STATUS_MISMATCH),
        "significance_testable_count": sum(
            1 for v in comparable if v.significance_testable),
        "delta_available_count": sum(
            1 for v in comparable if v.metric_delta is not None),
    }


def build_analysis(payload: Mapping[str, Any], *,
                   config: Mapping[str, Any] | None = None) -> AnalysisBundle:
    """完整对比分析纯函数：校验 → 判定 → 矩阵 → 重算 → 哈希链。

    无文件 IO、无网络、无外部状态；同一输入两次调用产出完全一致。
    """
    if not isinstance(payload, Mapping):
        raise BaselineInputError("075_input 顶层必须是对象")
    for key in ("study", "baselines"):
        if key not in payload:
            raise BaselineInputError(f"075_input 缺字段 {key!r}")

    raw_study = payload["study"]
    study_source = raw_study if isinstance(raw_study, list) else [raw_study]
    study_list = build_work_records(study_source, where="study",
                                    expected_role="study")
    study = study_list[0]
    if study.metric_value is None:
        raise BaselineInputError("本研究结果必须提供可解析的指标值")

    baselines = build_work_records(payload["baselines"], where="baselines",
                                   expected_role="baseline")
    aliases_compiled = build_alias_index(payload.get("aliases", {}))
    cfg = dict(config) if config is not None else config_from_payload(
        payload.get("thresholds", {}))

    genesis_payload = rounded_floats({
        "step": STEP_NUM,
        "study": study.to_dict(),
        "baselines": [b.to_dict() for b in baselines],
        "config": cfg,
        "aliases": {k: [list(p) for p in v]
                    for k, v in aliases_compiled.items()},
    })
    genesis = sha256_obj(genesis_payload)

    targets: list[WorkRecord | None] = list(baselines) if baselines else [None]
    verdicts: list[ComparisonVerdict] = []
    prev = genesis
    for target in targets:
        verdict = build_verdict(study, target, aliases_compiled, cfg,
                                prev_hash=prev)
        verdicts.append(verdict)
        prev = verdict.record_hash

    matrix = build_matrix_rows(verdicts)
    recompute = recompute_verdicts(study, baselines, aliases_compiled, cfg,
                                   genesis=genesis, reference=verdicts)
    chain = verify_hash_chain(verdicts, genesis)
    return AnalysisBundle(
        study=study,
        baselines=baselines,
        verdicts=verdicts,
        matrix=matrix,
        config=cfg,
        aliases={k: [list(pair) for pair in pairs]
                 for k, pairs in aliases_compiled.items()},
        recompute_check={
            "ok": bool(recompute["ok"]),
            "checked": int(recompute["checked"]),
            "mismatches": list(recompute["mismatches"]),
        },
        chain_check=chain,
        missing_baseline=not baselines,
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )


# ---------------------------------------------------------------------------
# 5. 判定口径成文（与主产物同写，供人工复核）
# ---------------------------------------------------------------------------

METHODOLOGY_NOTE = (
    "口径与判定（本段文字与阈值同写入主产物，供人工复核）：\n"
    "1) 比较维度固定为数据集、指标定义、评估口径、样本范围四项，顺序固定；"
    "指标名称另行核对，名称不同即视为指标定义不可比。\n"
    "2) 两侧条件先做书写规范化（NFKC、大小写、空白、分隔符），再按输入"
    "显式提供的别名表归一；程序不内置任何数据集或指标的语义等价关系。"
    "编辑距离只作为疑似书写接近的提示，不放宽可比条件。\n"
    "3) 只有四个维度全部可比，才计算本研究值减基线值的差值、相对差、"
    "按指标极性换算的方向差与差值符号三分类；任一维度不满足均不计算。\n"
    "4) 缺基线记录、基线缺指标值、缺任一维度条件或维度不一致，一律输出"
    "「无法比较」，并逐条列出缺哪个条件或哪个条件不一致；不输出方向性或"
    "优劣性措辞。\n"
    "5) 显著性使用两侧离散度与样本数构造差值标准误 sqrt(s1^2/n1+s2^2/n2)，"
    "双侧正态尾概率与 alpha 比较；任一侧离散度或样本数不足时如实标注"
    "不可检验，不臆造概率值。\n"
    "6) 逐条判定串成 SHA-256 哈希链，另用原始记录独立第二遍重算并比对"
    "状态、差值与概率；全部一致才算可复核。\n"
)


def methodology_definition(config: Mapping[str, Any]) -> dict[str, Any]:
    """把判定口径整理为结构化对象。"""
    return {
        "dimensions": list(COMPARISON_DIMENSIONS),
        "dimension_labels": dict(DIMENSION_LABELS),
        "comparable_rule": "四维度全部相等（规范化 + 输入别名）才可比",
        "metric_name_rule": "指标名称规范化后必须相等",
        "edit_distance_role": "仅作书写接近提示，不改变可比判定",
        "delta_rule": "study.metric_value - baseline.metric_value",
        "direction_rule": "sign(delta)，以 direction_epsilon 判零",
        "significance_rule": "z=|delta|/sqrt(s1^2/n1+s2^2/n2)；双侧尾概率 < alpha",
        "incomparable_rule": "缺基线/缺指标值/缺任一条件/条件不一致 => 无法比较",
        "claim_policy": "仅报告差值与符号，不输出优劣性措辞",
        "alpha": float(config.get("alpha", 0.05)),
        "direction_epsilon": float(config.get("direction_epsilon", 1e-9)),
        "min_sample_count_for_test": int(
            config.get("min_sample_count_for_test", 2)),
    }


# ---------------------------------------------------------------------------
# 6. 多格式产物渲染
# ---------------------------------------------------------------------------


def render_study_rows(analysis: Mapping[str, Any]) -> list[list[Any]]:
    study = WorkRecord.from_dict(analysis["study"])
    return [
        ["工作编号", study.work_id],
        ["角色", study.role],
        ["指标名称", study.metric_name],
        ["指标值", study.metric_value],
        ["指标极性", study.metric_polarity],
        ["数据集", study.dataset],
        ["指标定义", study.metric_definition],
        ["评估口径", study.evaluation_protocol],
        ["样本范围", study.sample_scope],
        ["样本数", study.sample_count],
        ["离散度", study.dispersion],
        ["来源标识", study.source_ref],
        ["附加条件", io.dumps_json(study.extra_conditions, pretty=False)],
    ]


def render_comparable_rows(analysis: Mapping[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for verdict in analysis["verdicts"]:
        v = ComparisonVerdict.from_dict(verdict) \
            if isinstance(verdict, Mapping) else verdict
        if not v.comparable:
            continue
        rows.append([
            v.baseline_id,
            f"{v.metric_delta:.6g}" if v.metric_delta is not None else "—",
            f"{v.relative_delta:.6g}" if v.relative_delta is not None else "—",
            f"{v.oriented_delta:.6g}" if v.oriented_delta is not None else "—",
            v.direction,
            f"{v.p_two_sided:.6g}" if v.p_two_sided is not None else "—",
            "是" if v.significance_testable else "否",
        ])
    return rows


def render_incomparable_rows(analysis: Mapping[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for verdict in analysis["verdicts"]:
        v = ComparisonVerdict.from_dict(verdict) \
            if isinstance(verdict, Mapping) else verdict
        if v.comparable:
            continue
        labels = [DIMENSION_LABELS.get(d, d) for d in v.missing_conditions]
        bad = [DIMENSION_LABELS.get(d, d) for d in v.mismatched_dimensions]
        rows.append([
            v.baseline_id or "—",
            v.status,
            "、".join(labels) or "—",
            "、".join(bad) or "—",
            v.note,
        ])
    return rows


def render_matrix_rows(analysis: Mapping[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for row in analysis["matrix"]:
        matrix_row = MatrixRow.from_dict(row) if isinstance(row, Mapping) else row
        cells = ["是" if matrix_row.cells.get(dim, False) else "否"
                 for dim in COMPARISON_DIMENSIONS]
        rows.append([matrix_row.baseline_id or "—", *cells,
                     "是" if matrix_row.overall else "否"])
    return rows


def render_verdict_rows(analysis: Mapping[str, Any]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for verdict in analysis["verdicts"]:
        v = ComparisonVerdict.from_dict(verdict) \
            if isinstance(verdict, Mapping) else verdict
        passed = sum(1 for c in v.checks if c.comparable)
        total = len(v.checks)
        rows.append([
            v.baseline_id or "—",
            v.status,
            f"{passed}/{total}",
            v.metric_delta if v.metric_delta is not None else "—",
            v.direction,
            v.note,
        ])
    return rows


def render_report_md(analysis: Mapping[str, Any], cross_refs: Mapping[str, Any],
                     ctx: Any) -> str:
    """主产物：同条件对比声明 + 无法比较逐条理由 + 可比性矩阵 + 血缘。"""
    spec = spec_of(STEP_NUM)
    cfg = analysis["config"]
    summary = summarize_verdicts([
        ComparisonVerdict.from_dict(v) if isinstance(v, Mapping) else v
        for v in analysis["verdicts"]
    ])
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 基线对比表",
        "",
        "> 本文由程序依据本次真实计算渲染，不手写研究定位；"
        "所有判定与数值均来自输入记录与判定内核。",
        "",
    ]

    def heading(index: int, title: str) -> None:
        lines.append(f"## {index}. {title}")
        lines.append("")

    heading(1, REPORT_SECTIONS[0])
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["职责", spec.duty], ["输入", spec.inputs],
         ["输出", spec.outputs], ["主产物", spec.artifact_rel],
         ["验收标准", "同条件对比声明；缺基线时明说无法比较"],
         ["数据来源", "SYNTHETIC_SELFTEST" if analysis["synthetic"]
          else "RESEARCHER_INPUT"]],
    ))
    lines.append("")

    heading(2, REPORT_SECTIONS[1])
    lines.append(METHODOLOGY_NOTE.replace("\n", "\n\n"))
    lines.append("")
    lines.append(io.markdown_table(
        ["阈值项", "取值"],
        [["alpha", cfg.get("alpha")],
         ["direction_epsilon", cfg.get("direction_epsilon")],
         ["min_sample_count_for_test", cfg.get("min_sample_count_for_test")]],
    ))
    lines.append("")

    heading(3, REPORT_SECTIONS[2])
    lines.append(io.markdown_table(["字段", "值"], render_study_rows(analysis)))
    lines.append("")

    heading(4, REPORT_SECTIONS[3])
    comparable_rows = render_comparable_rows(analysis)
    if comparable_rows:
        lines.append("同条件对比声明：以下条目四维度均一致，仅对这些条目报告差值。")
        lines.append("")
        lines.append(io.markdown_table(
            ["基线编号", "差值", "相对差", "方向差", "差值符号",
             "双侧尾概率", "可检验"], comparable_rows))
    else:
        lines.append("同条件对比声明：本次无同条件可比基线，不声明任何差值。")
    lines.append("")

    heading(5, REPORT_SECTIONS[4])
    incomparable_rows = render_incomparable_rows(analysis)
    if incomparable_rows:
        lines.append(io.markdown_table(
            ["基线编号", "判定状态", "缺条件", "不一致条件", "说明"],
            incomparable_rows))
    else:
        lines.append("本次无不可比条目。")
    lines.append("")

    heading(6, REPORT_SECTIONS[5])
    lines.append(io.markdown_table(
        ["基线编号", *[DIMENSION_LABELS[d] for d in COMPARISON_DIMENSIONS],
         "整体可比"], render_matrix_rows(analysis)))
    lines.append("")

    heading(7, REPORT_SECTIONS[6])
    lines.append(io.markdown_table(
        ["基线编号", "判定状态", "维度通过数", "差值", "差值符号", "说明"],
        render_verdict_rows(analysis)))
    lines.append("")
    lines.append(io.markdown_table(
        ["汇总项", "数量"],
        [["基线记录数", summary["baseline_records"]],
         ["判定条目数", summary["total"]],
         ["同条件可比", summary["comparable_count"]],
         ["无法比较", summary["incomparable_count"]],
         ["缺基线", summary["missing_baseline_count"]],
         ["缺条件", summary["missing_condition_count"]],
         ["条件不一致", summary["mismatch_count"]],
         ["显著性可检验", summary["significance_testable_count"]]],
    ))
    lines.append("")

    heading(8, REPORT_SECTIONS[7])
    chain = analysis["chain_check"]
    recompute = analysis["recompute_check"]
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["链头", chain.get("genesis", "")],
         ["链尾", chain.get("head", "")],
         ["链长", chain.get("length", chain.get("checked", 0))],
         ["链校验", "一致" if chain.get("ok") else "不一致"],
         ["独立重算条数", recompute.get("checked", 0)],
         ["独立重算", "一致" if recompute.get("ok") else "不一致"],
         ["重算不一致项", ",".join(recompute.get("mismatches", [])) or "无"]],
    ))
    lines.append("")

    heading(9, REPORT_SECTIONS[8])
    ref_rows = [
        [r["step"], "是" if r["available"] else "否",
         "是" if r["referenced"] else "否", r["reason"],
         r["sha256"][:16] + "…" if r["sha256"] else "—"]
        for r in cross_refs["records"]
    ]
    lines.append(io.markdown_table(
        ["步骤号", "产物可用", "纳入血缘", "原因", "SHA-256(前16位)"],
        ref_rows if ref_rows else [["—", "—", "—", "无目标", "—"]]))
    lines.append("")
    lines.append(cross_refs.get("note", ""))
    lines.append("")

    heading(10, REPORT_SECTIONS[9])
    origin_rows = [
        [o["name"], o["origin"], o["path"],
         o["sha256"][:16] + "…" if o.get("sha256") else "—"]
        for o in ctx.data_origins
    ]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows if origin_rows else [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        "- 本报告只做结构化判定与真实计算，不替研究者写研究定位，"
        "不把格式层面的合法性说成内容已核实。",
        "- 差值符号仅表示数值相减的结果，不代表任何优劣性判断。",
        "- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，"
        "其产物不是科研证据，仅用于验证代码路径真实可执行。",
        "",
    ])
    return "\n".join(lines)


def render_comparison_payload(analysis: Mapping[str, Any],
                              cross_refs: Mapping[str, Any],
                              ctx: Any) -> dict[str, Any]:
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "methodology": METHODOLOGY_NOTE,
        "methodology_definition": methodology_definition(analysis["config"]),
        "thresholds": dict(analysis["config"]),
        "data_origin": "SYNTHETIC_SELFTEST" if analysis["synthetic"]
                       else "RESEARCHER_INPUT",
        "notice": analysis["notice"],
        "synthetic": bool(analysis["synthetic"]),
        "study": analysis["study"],
        "baselines": analysis["baselines"],
        "verdicts": analysis["verdicts"],
        "summary": summarize_verdicts([
            ComparisonVerdict.from_dict(v) for v in analysis["verdicts"]]),
        "missing_baseline": bool(analysis["missing_baseline"]),
        "recompute_check": analysis["recompute_check"],
        "chain_check": analysis["chain_check"],
        "aliases": analysis["aliases"],
        "upstream_cross_references": dict(cross_refs),
        "data_origins": list(ctx.data_origins),
        "verification_files": [ARTIFACT_VERIFICATION, ARTIFACT_SELFTEST],
    }


def render_matrix_payload(analysis: Mapping[str, Any]) -> dict[str, Any]:
    rows = analysis["matrix"]
    return {
        "step": STEP_NUM,
        "dimensions": list(COMPARISON_DIMENSIONS),
        "dimension_labels": dict(DIMENSION_LABELS),
        "basis": "规范化 + 输入别名归一后完全相等",
        "rows": rows,
        "comparable_count": sum(1 for r in rows if r.get("overall")),
        "incomparable_count": sum(1 for r in rows if not r.get("overall")),
    }


def render_verdict_jsonl(analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = [{
        "record_type": "genesis",
        "baseline_id": "",
        "status": "chain_genesis",
        "comparable": False,
        "missing_conditions": [],
        "mismatched_dimensions": [],
        "metric_delta": None,
        "direction": "not_computed",
        "p_two_sided": None,
        "note": analysis["chain_check"].get("genesis", ""),
        "record_hash": analysis["chain_check"].get("genesis", ""),
    }]
    for verdict in analysis["verdicts"]:
        v = ComparisonVerdict.from_dict(verdict)
        records.append({
            "record_type": "verdict",
            "baseline_id": v.baseline_id,
            "status": v.status,
            "comparable": v.comparable,
            "missing_conditions": v.missing_conditions,
            "mismatched_dimensions": v.mismatched_dimensions,
            "metric_delta": v.metric_delta,
            "direction": v.direction,
            "p_two_sided": v.p_two_sided,
            "note": v.note,
            "record_hash": v.record_hash,
        })
    records.append({
        "record_type": "head",
        "baseline_id": "",
        "status": "chain_head",
        "comparable": False,
        "missing_conditions": [],
        "mismatched_dimensions": [],
        "metric_delta": None,
        "direction": "not_computed",
        "p_two_sided": None,
        "note": analysis["chain_check"].get("head", ""),
        "record_hash": analysis["chain_check"].get("head", ""),
    })
    return records


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(analysis: Mapping[str, Any],
                                cross_refs: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                missing_probe: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "summary": summarize_verdicts([
            ComparisonVerdict.from_dict(v) for v in analysis["verdicts"]]),
        "recompute_check": analysis["recompute_check"],
        "chain_check": analysis["chain_check"],
        "missing_baseline_probe": dict(missing_probe),
        "upstream_cross_references": dict(cross_refs),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for c in cases if c["passed"]),
        },
        "statement": "所有核验项均基于真实计算与产物内容，缺一即判不合格",
    }


# ---------------------------------------------------------------------------
# 7. 输入装载、可选上游与缺基线探针
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 075_input.json；缺输入直接抛 EvidenceError 阻塞，不兜底造假。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise BaselineInputError("075_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise BaselineInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise BaselineInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return dict(payload), config


def collect_upstream_refs(ctx: Any,
                          payload: Mapping[str, Any]) -> dict[str, Any]:
    """对可选上游 070/022 记录可用状态，缺失如实标注且不作为失败。"""
    raw_targets = payload.get("upstream_cross_references",
                              list(DEFAULT_UPSTREAM_TARGETS))
    if not isinstance(raw_targets, list):
        raw_targets = list(DEFAULT_UPSTREAM_TARGETS)
    targets = [int(x) for x in raw_targets]
    records: list[dict[str, Any]] = []
    for num in targets:
        if num >= STEP_NUM or num < 1:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "future_or_self_step_cannot_be_upstream",
                "path": "", "sha256": "",
            })
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({
                "step": num, "available": False, "referenced": False,
                "reason": "upstream_artifact_missing",
                "path": "", "sha256": "",
            })
            continue
        origin = next((o for o in ctx.data_origins
                       if o.get("name") == f"upstream_{num:03d}"), None)
        records.append({
            "step": num, "available": True, "referenced": True,
            "reason": "upstream_artifact_present",
            "path": str(view.path).replace("\\", "/"),
            "sha256": str(origin.get("sha256", "")) if origin else "",
        })
    available = sum(1 for r in records if r["available"])
    return {
        "targets": targets,
        "records": records,
        "available": available,
        "unavailable": len(records) - available,
        "note": "上游缺失不作失败；未来步骤不可作为上游，如实记录不可用",
    }


def probe_missing_baseline(study: WorkRecord,
                           aliases: Mapping[str, Mapping[str, str]],
                           config: Mapping[str, Any]) -> dict[str, Any]:
    """真实执行一次「无基线」判定，供验收断言核对无法比较分支。"""
    verdict = build_verdict(study, None, aliases, config)
    return {
        "probe_id": "MISSING_BASELINE_PROBE",
        "status": verdict.status,
        "comparable": bool(verdict.comparable),
        "note": verdict.note,
        "missing_conditions": list(verdict.missing_conditions),
        "metric_delta": verdict.metric_delta,
        "p_two_sided": verdict.p_two_sided,
    }


# ---------------------------------------------------------------------------
# 8. 自测辅助：确定性用例记录与异常断言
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


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、数值内核、数据模型、三分支判定、矩阵与重算闭环。

    所有测试材料都在本函数体内内联构造；数值内核用已知参考值验证；
    同条件 / 异条件 / 缺基线三条分支都通过 build_analysis 真实运行覆盖。
    """
    cases: list[dict[str, Any]] = []

    def material() -> dict[str, Any]:
        """本函数内的合成材料只用于自测，不写入任何科研产物。"""
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "study": {
                "work_id": "SELF-STUDY",
                "role": "study",
                "metric_name": "metric_alpha",
                "metric_value": 0.812,
                "metric_polarity": "positive_polarity",
                "dispersion": 0.043,
                "sample_count": 120,
                "dataset": "Data-Bench-One",
                "metric_definition": "metric_alpha/strict/v1",
                "evaluation_protocol": "protocol_closed/seed_fixed",
                "sample_scope": "scope_test/adult",
                "source_ref": "self:study",
                "extra_conditions": {"language": "en"},
            },
            "baselines": [
                {
                    "work_id": "SELF-EXACT",
                    "role": "baseline",
                    "metric_name": "metric_alpha",
                    "metric_value": 0.740,
                    "metric_polarity": "positive_polarity",
                    "dispersion": 0.051,
                    "sample_count": 118,
                    "dataset": "data_bench_one",
                    "metric_definition": "metric_alpha/strict/v1",
                    "evaluation_protocol": "protocol_closed/seed_fixed",
                    "sample_scope": "scope_test/adult",
                    "source_ref": "self:exact",
                    "extra_conditions": {},
                },
                {
                    "work_id": "SELF-ALIAS",
                    "role": "baseline",
                    "metric_name": "metric_alpha",
                    "metric_value": 0.700,
                    "metric_polarity": "positive_polarity",
                    "dispersion": 0.050,
                    "sample_count": 100,
                    "dataset": "bench1",
                    "metric_definition": "ma/strict/v1",
                    "evaluation_protocol": "protocol_closed/seed_fixed",
                    "sample_scope": "scope_test/adult",
                    "source_ref": "self:alias",
                    "extra_conditions": {},
                },
                {
                    "work_id": "SELF-OTHER",
                    "role": "baseline",
                    "metric_name": "metric_alpha",
                    "metric_value": 0.690,
                    "metric_polarity": "positive_polarity",
                    "dispersion": 0.050,
                    "sample_count": 100,
                    "dataset": "another_bench",
                    "metric_definition": "metric_alpha/strict/v1",
                    "evaluation_protocol": "protocol_closed/seed_fixed",
                    "sample_scope": "scope_test/adult",
                    "source_ref": "self:other",
                    "extra_conditions": {},
                },
                {
                    "work_id": "SELF-NO-PROTO",
                    "role": "baseline",
                    "metric_name": "metric_alpha",
                    "metric_value": 0.680,
                    "metric_polarity": "positive_polarity",
                    "dispersion": 0.050,
                    "sample_count": 100,
                    "dataset": "Data-Bench-One",
                    "metric_definition": "metric_alpha/strict/v1",
                    "evaluation_protocol": "N/A",
                    "sample_scope": "scope_test/adult",
                    "source_ref": "self:no-proto",
                    "extra_conditions": {},
                },
                {
                    "work_id": "SELF-NO-VALUE",
                    "role": "baseline",
                    "metric_name": "metric_alpha",
                    "metric_value": None,
                    "metric_polarity": "positive_polarity",
                    "dispersion": None,
                    "sample_count": 0,
                    "dataset": "Data-Bench-One",
                    "metric_definition": "metric_alpha/strict/v1",
                    "evaluation_protocol": "protocol_closed/seed_fixed",
                    "sample_scope": "scope_test/adult",
                    "source_ref": "self:no-value",
                    "extra_conditions": {},
                },
            ],
            "aliases": {
                "dataset": [["bench1", "Data-Bench-One"]],
                "metric_definition": [["ma/strict/v1", "metric_alpha/strict/v1"]],
                "evaluation_protocol": [],
                "sample_scope": [],
            },
            "thresholds": {
                "alpha": 0.05,
                "direction_epsilon": 1e-9,
                "min_sample_count_for_test": 2,
            },
        }

    payload = material()
    cfg = config_from_payload(payload["thresholds"])
    study = WorkRecord.from_dict(payload["study"])
    baselines = [WorkRecord.from_dict(b) for b in payload["baselines"]]
    aliases = build_alias_index(payload["aliases"])
    analysis = build_analysis(payload, config=cfg)

    # --- A. 规格与常量 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 75))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("comparison_dimensions_four",
                       len(COMPARISON_DIMENSIONS), 4))
    cases.append(_case("status_values_four", len(STATUS_VALUES), 4))

    # --- B. 文本规范化、确定性序列化与数值内核（含已知参考值） ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("normal_cdf_1_96", round(normal_cdf(1.96), 7),
                       0.9750021))
    cases.append(_case("two_sided_p_1_96", round(two_sided_normal_p(1.96), 7),
                       0.0499958))
    cases.append(_case("direction_positive", direction_of(0.5, 1e-9),
                       "positive"))
    cases.append(_case("direction_negative", direction_of(-0.5, 1e-9),
                       "negative"))
    cases.append(_case("direction_zero", direction_of(1e-12, 1e-9), "zero"))
    cases.append(_case("parse_metric_percent", parse_metric_value("81.2%"),
                       0.812, tolerance=1e-12))
    cases.append(_case("parse_metric_invalid", parse_metric_value("n/a"), None))
    cases.append(_case("normalize_condition_case_and_separator",
                       normalize_condition_text(" Data-Bench-One "),
                       "databenchone"))
    cases.append(_case("normalize_condition_missing_token",
                       normalize_condition_text("N/A"), ""))
    cases.append(_case("relative_delta_zero_denominator",
                       relative_delta_of(0.1, 0.0), None))

    # --- C. 数据模型 JSON 往返 ---
    cases.append(_case("work_record_roundtrip",
                       WorkRecord.from_dict(payload["study"]).to_dict(),
                       payload["study"]))
    first_check = _dimension_check("dataset", study, baselines[0], aliases)
    cases.append(_case("condition_check_roundtrip",
                       ConditionCheck.from_dict(first_check.to_dict()).to_dict(),
                       first_check.to_dict()))
    first_verdict = ComparisonVerdict.from_dict(analysis.verdicts[0].to_dict())
    cases.append(_case("verdict_roundtrip",
                       ComparisonVerdict.from_dict(
                           first_verdict.to_dict()).to_dict(),
                       first_verdict.to_dict()))
    first_matrix = MatrixRow.from_dict(analysis.matrix[0].to_dict())
    cases.append(_case("matrix_row_roundtrip",
                       MatrixRow.from_dict(first_matrix.to_dict()).to_dict(),
                       first_matrix.to_dict()))
    cases.append(_case("analysis_bundle_roundtrip",
                       AnalysisBundle.from_dict(
                           analysis.to_dict()).to_dict(),
                       analysis.to_dict()))

    # --- D. 单维度可比性判定 ---
    cases.append(_case("dimension_exact_equal", first_check.comparable, True))
    alias_check = _dimension_check("dataset", study, baselines[1], aliases)
    cases.append(_case("dimension_alias_equal", alias_check.comparable, True))
    cases.append(_case("dimension_alias_applied", alias_check.alias_applied,
                       True))
    empty_study = WorkRecord.from_dict(payload["study"])
    empty_study.dataset = ""
    cases.append(_case("dimension_missing_study",
                       _dimension_check("dataset", empty_study,
                                        baselines[0], aliases).status,
                       "condition_missing_study"))
    empty_baseline = WorkRecord.from_dict(payload["baselines"][0])
    empty_baseline.dataset = ""
    cases.append(_case("dimension_missing_baseline",
                       _dimension_check("dataset", study,
                                        empty_baseline, aliases).status,
                       "condition_missing_baseline"))
    cases.append(_case("dimension_dataset_mismatch",
                       _dimension_check("dataset", study,
                                        baselines[2], aliases).status,
                       "condition_mismatch"))
    other_metric = WorkRecord.from_dict(payload["baselines"][0])
    other_metric.metric_name = "metric_beta"
    cases.append(_case("dimension_metric_name_mismatch",
                       _dimension_check("metric_definition", study,
                                        other_metric, aliases).status,
                       "metric_name_mismatch"))
    near_baseline = WorkRecord.from_dict(payload["baselines"][0])
    near_baseline.dataset = "Data-Bench-Two"
    near_check = _dimension_check("dataset", study, near_baseline, aliases)
    cases.append(_case("dimension_near_match_not_comparable",
                       near_check.comparable, False))
    cases.append(_case("dimension_near_match_flagged", near_check.near_match,
                       True))
    cases.append(_case("all_dimensions_count",
                       len(check_all_dimensions(study, baselines[0], aliases)),
                       4))

    # --- E. 三分支判定：同条件 / 异条件 / 缺基线 ---
    same = build_verdict(study, baselines[0], aliases, cfg)
    cases.append(_case("verdict_same_conditions_status", same.status,
                       STATUS_COMPARABLE))
    cases.append(_case("verdict_same_conditions_delta",
                       round(same.metric_delta, 6), round(0.812 - 0.740, 6)))
    cases.append(_case("verdict_same_conditions_significance",
                       same.significance_testable, True))
    cases.append(_case("verdict_same_conditions_p_below_alpha",
                       same.p_two_sided < cfg["alpha"], True))
    missing = build_verdict(study, None, aliases, cfg)
    cases.append(_case("verdict_missing_baseline_status", missing.status,
                       STATUS_MISSING_BASELINE))
    cases.append(_case("verdict_missing_baseline_says_incomparable",
                       "无法比较" in missing.note, True))
    cases.append(_case("verdict_missing_baseline_no_delta",
                       missing.metric_delta, None))
    no_value = build_verdict(study, baselines[4], aliases, cfg)
    cases.append(_case("verdict_missing_metric_value_status", no_value.status,
                       STATUS_MISSING_BASELINE))
    missing_cond = build_verdict(study, baselines[3], aliases, cfg)
    cases.append(_case("verdict_missing_condition_status",
                       missing_cond.status, STATUS_MISSING_CONDITION))
    cases.append(_case("verdict_missing_condition_lists_dimension",
                       "evaluation_protocol" in missing_cond.missing_conditions,
                       True))
    cases.append(_case("verdict_missing_condition_no_p",
                       missing_cond.p_two_sided, None))
    mismatch = build_verdict(study, baselines[2], aliases, cfg)
    cases.append(_case("verdict_mismatch_status", mismatch.status,
                       STATUS_MISMATCH))
    cases.append(_case("verdict_mismatch_lists_dimension",
                       "dataset" in mismatch.mismatched_dimensions, True))
    cases.append(_case("verdict_mismatch_no_delta", mismatch.metric_delta, None))
    no_dispersion = WorkRecord.from_dict(payload["baselines"][0])
    no_dispersion.dispersion = None
    untestable = build_verdict(study, no_dispersion, aliases, cfg)
    cases.append(_case("verdict_untestable_comparable", untestable.comparable,
                       True))
    cases.append(_case("verdict_untestable_significance",
                       untestable.significance_testable, False))
    negative = WorkRecord.from_dict(payload["study"])
    negative.metric_polarity = "negative_polarity"
    oriented = build_verdict(negative, baselines[0], aliases, cfg)
    cases.append(_case("verdict_negative_polarity_orientation",
                       round(oriented.oriented_delta, 6),
                       round(-(0.812 - 0.740), 6)))

    # --- F. 整体分析、矩阵、重算与渲染 ---
    summary = summarize_verdicts(list(analysis.verdicts))
    cases.append(_case("analysis_baseline_count", len(analysis.baselines), 5))
    cases.append(_case("analysis_verdict_count", len(analysis.verdicts), 5))
    cases.append(_case("analysis_comparable_count",
                       summary["comparable_count"], 2))
    cases.append(_case("analysis_missing_baseline_count",
                       summary["missing_baseline_count"], 1))
    cases.append(_case("analysis_missing_condition_count",
                       summary["missing_condition_count"], 1))
    cases.append(_case("analysis_mismatch_count", summary["mismatch_count"], 1))
    cases.append(_case("matrix_row_count", len(analysis.matrix), 5))
    cases.append(_case("matrix_first_row_overall",
                       analysis.matrix[0].overall, True))
    cases.append(_case("matrix_mismatch_row_overall",
                       analysis.matrix[2].overall, False))
    cases.append(_case("analysis_recompute_ok",
                       analysis.recompute_check["ok"], True))
    cases.append(_case("analysis_chain_ok", analysis.chain_check["ok"], True))
    cases.append(_case("analysis_chain_length",
                       analysis.chain_check["checked"], 5))
    empty_payload = material()
    empty_payload["baselines"] = []
    empty_analysis = build_analysis(empty_payload, config=cfg)
    cases.append(_case("no_baseline_verdict_count",
                       len(empty_analysis.verdicts), 1))
    cases.append(_case("no_baseline_status",
                       empty_analysis.verdicts[0].status,
                       STATUS_MISSING_BASELINE))
    cases.append(_case("no_baseline_says_incomparable",
                       "无法比较" in empty_analysis.verdicts[0].note, True))
    probe_ctx = argparse.Namespace(data_origins=[])
    probe_refs = {
        "records": [{"step": 70, "available": False, "referenced": False,
                     "reason": "upstream_artifact_missing", "sha256": ""}],
        "note": "自测上游状态",
    }
    report = render_report_md(analysis.to_dict(), probe_refs, probe_ctx)
    cases.append(_case("report_has_incomparable_wording",
                       "无法比较" in report, True))
    cases.append(_case("report_has_same_condition_statement",
                       "同条件对比声明" in report, True))
    cases.append(_case("report_no_directional_claim",
                       all(fragment not in report
                           for fragment in DIRECTIONAL_CLAIM_FRAGMENTS), True))
    cases.append(_case("report_renders_every_section",
                       all(title in report for title in REPORT_SECTIONS), True))
    jsonl = render_verdict_jsonl(analysis.to_dict())
    cases.append(_case("jsonl_first_genesis", jsonl[0]["record_type"],
                       "genesis"))
    cases.append(_case("jsonl_last_head", jsonl[-1]["record_type"], "head"))
    cases.append(_case("jsonl_verdict_count",
                       sum(1 for r in jsonl if r["record_type"] == "verdict"),
                       5))

    # --- G. 输入不合规必须抛错，不返回兜底结果 ---
    cases.append(_case("invalid_alpha_raises",
                       _expect_raises(lambda: config_from_payload({"alpha": 1.5}),
                                      BaselineInputError), True))
    cases.append(_case("invalid_alias_pair_raises",
                       _expect_raises(
                           lambda: build_alias_index({"dataset": [["only"]]}),
                           AliasTableError), True))
    cases.append(_case("invalid_work_id_raises",
                       _expect_raises(
                           lambda: validate_work_record(
                               WorkRecord("bad id!"), index=0,
                               where="self-test"),
                           WorkRecordError), True))
    cases.append(_case("invalid_polarity_raises",
                       _expect_raises(
                           lambda: validate_work_record(
                               WorkRecord("SELF-BAD", metric_polarity="unknown"),
                               index=0, where="self-test"),
                           WorkRecordError), True))
    no_study_value = material()
    no_study_value["study"]["metric_value"] = None
    cases.append(_case("study_without_value_raises",
                       _expect_raises(
                           lambda: build_analysis(no_study_value, config=cfg),
                           BaselineInputError), True))

    return cases


# ---------------------------------------------------------------------------
# 10. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step075(Step):
    """075 baseline_comparison：同条件可比判定与无法比较的显式声明。"""

    SPEC_NUM = 75  # 与 steps_data.py 的 num=75 对应（审计按字面量校验）
    requires_human = False
    description = ("在数据集/指标定义/评估口径/样本范围四个维度判定基线与本研究"
                   "是否同条件可比；仅同条件时计算差值与显著性，否则明确输出无法比较")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.analysis: AnalysisBundle | None = None
        self.cross_refs: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.missing_probe: dict[str, Any] = {}
        self.aliases_compiled: dict[str, dict[str, str]] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.aliases_compiled = build_alias_index(self.payload.get("aliases", {}))
        self.analysis = build_analysis(self.payload, config=self.config)
        self.cross_refs = collect_upstream_refs(self.ctx, self.payload)
        self.cases = self_test()
        self.missing_probe = probe_missing_baseline(
            self.analysis.study, self.aliases_compiled, self.config)

    def _write(self) -> list[Any]:
        assert self.analysis is not None
        store = self.store
        data = self.analysis.to_dict()
        written: list[Any] = [
            store.write_text(
                ARTIFACT_MAIN,
                render_report_md(data, self.cross_refs, self.ctx)),
            store.write_json(
                ARTIFACT_JSON,
                render_comparison_payload(data, self.cross_refs, self.ctx)),
            store.write_json(ARTIFACT_MATRIX, render_matrix_payload(data)),
            store.write_jsonl(ARTIFACT_VERDICTS_JSONL,
                              render_verdict_jsonl(data)),
            store.write_json(ARTIFACT_SELFTEST,
                             render_self_test_payload(self.cases)),
            store.write_json(
                ARTIFACT_VERIFICATION,
                render_verification_payload(data, self.cross_refs,
                                            self.cases, self.missing_probe)),
        ]
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        written = self._write()
        assert self.analysis is not None
        summary = summarize_verdicts(self.analysis.verdicts)
        return self.ctx.result(
            artifacts=written,
            metrics={
                "baseline_records": summary["baseline_records"],
                "comparable_count": summary["comparable_count"],
                "incomparable_count": summary["incomparable_count"],
                "missing_baseline_count": summary["missing_baseline_count"],
                "missing_condition_count": summary["missing_condition_count"],
                "mismatch_count": summary["mismatch_count"],
                "significance_testable_count":
                    summary["significance_testable_count"],
                "recompute_ok": self.analysis.recompute_check["ok"],
                "chain_ok": self.analysis.chain_check["ok"],
                "missing_baseline_probe_proved":
                    self.missing_probe["status"] == STATUS_MISSING_BASELINE,
                "upstream_available": self.cross_refs["available"],
                "upstream_unavailable": self.cross_refs["unavailable"],
                "self_test_passed": sum(1 for c in self.cases if c["passed"]),
                "self_test_total": len(self.cases),
                "data_origin": "SYNTHETIC_SELFTEST"
                               if self.analysis.synthetic else "RESEARCHER_INPUT",
            },
            note=("四维度全部同条件才计算差值与显著性；缺基线/缺条件/条件不一致"
                  "均输出无法比较并列出原因，不输出方向性判断"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把验收标准转成一整组基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main = self.store.read_json(ARTIFACT_JSON)
        matrix_payload = self.store.read_json(ARTIFACT_MATRIX)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        if report_text is None:
            report_text = self.store.read_text(ARTIFACT_MAIN)
        verdicts = [ComparisonVerdict.from_dict(v) for v in main["verdicts"]]
        baselines = {b["work_id"]: WorkRecord.from_dict(b)
                     for b in main["baselines"]}
        study = WorkRecord.from_dict(main["study"])

        required_keys = (
            "study", "baselines", "verdicts", "summary", "methodology",
            "methodology_definition", "recompute_check", "chain_check",
            "upstream_cross_references", "data_origins",
        )
        checks.append(Check(
            "structured_json_schema_complete",
            all(k in main for k in required_keys)
            and len(main["verdicts"]) == len(main["baselines"] or [{}])
            if main["baselines"] else
            all(k in main for k in required_keys) and len(main["verdicts"]) == 1,
            f"结构化 JSON 含 {sum(1 for k in required_keys if k in main)}"
            f"/{len(required_keys)} 个必需字段",
            ARTIFACT_JSON))

        checks.append(Check(
            "report_sections_complete",
            bool(report_text)
            and all(title in report_text for title in REPORT_SECTIONS),
            f"主产物含 {sum(1 for t in REPORT_SECTIONS if t in report_text)}"
            f"/{len(REPORT_SECTIONS)} 个规定章节",
            ARTIFACT_MAIN))

        jsonl = io.read_jsonl(self.store.resolve(ARTIFACT_VERDICTS_JSONL))
        verdict_records = [r for r in jsonl if r["record_type"] == "verdict"]
        checks.append(Check(
            "verdict_jsonl_matches_json",
            bool(jsonl) and jsonl[0]["record_type"] == "genesis"
            and jsonl[-1]["record_type"] == "head"
            and len(verdict_records) == len(verdicts),
            f"JSONL 含链头/链尾与 {len(verdict_records)} 条判定记录",
            ARTIFACT_VERDICTS_JSONL))

        rows = matrix_payload["rows"]
        matrix_ok = len(rows) == len(verdicts) and all(
            row["baseline_id"] == verdict.baseline_id
            and bool(row["overall"]) == bool(verdict.comparable)
            and set(row["cells"]) == set(COMPARISON_DIMENSIONS)
            for row, verdict in zip(rows, verdicts))
        checks.append(Check(
            "matrix_rows_match_verdicts",
            matrix_ok,
            f"可比性矩阵 {len(rows)} 行与逐条判定一一对应",
            ARTIFACT_MATRIX))

        comparable = [v for v in verdicts if v.comparable]
        same_ok = bool(comparable) and all(
            len(v.checks) == len(COMPARISON_DIMENSIONS)
            and all(c.comparable for c in v.checks)
            and {c.dimension for c in v.checks} == set(COMPARISON_DIMENSIONS)
            and v.metric_delta is not None
            for v in comparable)
        checks.append(Check(
            "same_condition_pairs_fully_checked",
            same_ok,
            f"{len(comparable)} 条同条件判定均覆盖四维度且给出差值",
            ARTIFACT_JSON))

        incomparable = [v for v in verdicts if not v.comparable]
        reason_ok = all(
            "无法比较" in v.note
            and (bool(v.missing_conditions) or bool(v.mismatched_dimensions))
            for v in incomparable)
        checks.append(Check(
            "incomparable_pairs_state_reason",
            bool(incomparable) and reason_ok,
            f"{len(incomparable)} 条无法比较判定均含原因字段与明确措辞",
            ARTIFACT_JSON))

        checks.append(Check(
            "no_values_for_incomparable_pairs",
            all(v.metric_delta is None and v.p_two_sided is None
                for v in incomparable),
            "所有无法比较条目均不携带差值与概率",
            ARTIFACT_JSON))

        probe = verification["missing_baseline_probe"]
        checks.append(Check(
            "missing_baseline_probe_incomparable",
            probe["status"] == STATUS_MISSING_BASELINE
            and not probe["comparable"]
            and "无法比较" in probe["note"]
            and probe["metric_delta"] is None,
            "专门的缺基线探针输出无法比较且不给差值",
            ARTIFACT_VERIFICATION))

        recomputed_deltas: list[bool] = []
        for verdict in comparable:
            baseline = baselines.get(verdict.baseline_id)
            if baseline is None or baseline.metric_value is None:
                recomputed_deltas.append(False)
                continue
            expected = (study.metric_value if study.metric_value is not None
                        else 0.0) - float(baseline.metric_value)
            recomputed_deltas.append(
                verdict.metric_delta is not None
                and abs(verdict.metric_delta - expected) <= 1e-9)
        checks.append(Check(
            "deltas_recomputed_from_artifact",
            bool(recomputed_deltas) and all(recomputed_deltas),
            f"从产物重算 {len(recomputed_deltas)} 个差值全部一致",
            ARTIFACT_VERDICTS_JSONL))

        p_checks: list[bool] = []
        for verdict in comparable:
            baseline = baselines.get(verdict.baseline_id)
            if baseline is None or not verdict.significance_testable:
                continue
            se = standard_error_pair(
                study, baseline,
                min_samples=int(main["thresholds"]["min_sample_count_for_test"]))
            if se is None or verdict.metric_delta is None \
                    or verdict.p_two_sided is None:
                p_checks.append(False)
                continue
            expected_p = two_sided_normal_p(abs(verdict.metric_delta) / se)
            p_checks.append(abs(verdict.p_two_sided - expected_p) <= 1e-9)
        checks.append(Check(
            "significance_recomputed_from_artifact",
            bool(p_checks) and all(p_checks),
            f"从产物重算 {len(p_checks)} 个双侧概率全部一致",
            ARTIFACT_VERIFICATION))

        chain = main["chain_check"]
        chain_recheck = verify_hash_chain(verdicts, chain.get("genesis", ""))
        checks.append(Check(
            "hash_chain_valid",
            bool(chain.get("ok")) and bool(chain_recheck["ok"])
            and chain.get("head") == chain_recheck["head"],
            f"哈希链 {len(verdicts)} 条，链头链尾与重算一致",
            ARTIFACT_VERDICTS_JSONL))

        recompute = main["recompute_check"]
        checks.append(Check(
            "independent_recompute_passed",
            bool(recompute.get("ok"))
            and int(recompute.get("checked", 0)) == len(verdicts),
            f"独立重算 {recompute.get('checked', 0)}/{len(verdicts)} 条一致",
            ARTIFACT_VERIFICATION))

        checks.append(Check(
            "report_states_same_condition_comparison",
            "同条件对比声明" in report_text and "同条件可比" in report_text,
            "主产物声明仅对同条件条目比较并给出差值",
            ARTIFACT_MAIN))

        checks.append(Check(
            "report_lists_incomparable_reasons",
            "无法比较" in report_text
            and all(v.baseline_id in report_text for v in incomparable),
            f"主产物逐条列出 {len(incomparable)} 条无法比较原因",
            ARTIFACT_MAIN))

        checks.append(Check(
            "report_has_no_directional_claim",
            all(fragment not in report_text
                for fragment in DIRECTIONAL_CLAIM_FRAGMENTS),
            "主产物不出现任何方向性或优劣性措辞",
            ARTIFACT_MAIN))

        origin = main["data_origin"]
        checks.append(Check(
            "report_declares_data_origin",
            origin in report_text and "数据来源" in report_text,
            f"主产物如实声明数据来源 {origin}",
            ARTIFACT_MAIN))

        refs = main["upstream_cross_references"]
        recorded = {r["step"] for r in refs["records"]}
        checks.append(Check(
            "upstream_cross_references_recorded",
            set(refs["targets"]).issubset(recorded)
            and all("reason" in r for r in refs["records"])
            and int(refs["available"]) + int(refs["unavailable"])
            == len(refs["records"]),
            f"上游 {len(recorded)} 个目标均登记可用/不可用状态",
            ARTIFACT_JSON))

        selftest = verification["self_test"]
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.cases) and all(c["passed"] for c in self.cases)
            and selftest["passed"] == selftest["total"]
            and selftest["total"] >= 40,
            f"内嵌自测 {selftest['passed']}/{selftest['total']} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step075


# ---------------------------------------------------------------------------
# 11. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 075 baseline_comparison：同条件可比判定与无法比较声明")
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
