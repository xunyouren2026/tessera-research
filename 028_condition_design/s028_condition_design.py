# -*- coding: utf-8 -*-
"""步骤 028/100 · condition_design（实验条件设计）。

规格（唯一来源：项目根 steps_data.py 的 num=28 条目，本模块不复制假规格）：
    职责  : 设计基线/改进/人工参考等对照条件
    输入  : 027（本实现以 028_input.json 载入设计输入，并可选读取 026/027 上游）
    输出  : 条件矩阵（每组目的+理由）
    产物  : outputs/028_conditions.json
    验收  : 至少含阴性/基线对照；每个条件说明排除什么混杂

本模块做的是一件真实、有限、可验证的软件工作：**把「因子 + 因子水平 +
条件（含类型、目的、理由、混杂排除说明）+ 样本分配」变成带 schema、带全组合
枚举去重、带单因子成对可比性判定、带确定性分层区组随机化、带守恒与平衡性复算、
带对照关系图、带程序化验收的结构化条件矩阵**。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出实验条件、因子或混杂变量。条件、因子、混杂说明、
      样本量、分层与权重必须来自 selftest_inputs/028_input.json（自检）或
      inputs/028_input.json（真实），缺输入即由框架抛 EvidenceError 阻塞。
    * 不把「随机化序列已生成」谎称为「受试者已入组」。这里只产生可复现的
      分配方案与逐单元记录，是否执行由研究者决定，requires_human=True。
    * 不把「格式合规」谎称为「混杂已被真实控制」。每个条件的混杂排除说明
      绑定到 026 混杂变量（可选上游）；上游缺失时如实记录为本地声明绑定，
      报告中显式写出绑定层级与缺失事实。
    * 不把合成自检材料冒充科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除 research_agent.core / io / spec 外不依赖第三方包。全组合枚举、
去重、单因子差异判定、关系图、确定性区组随机化、守恒与卡方/偏差平衡复算、
多格式渲染与确定性自测，全部在本文件内用标准库真实实现。可直接单跑：

    python 028_condition_design/s028_condition_design.py --self-test
    python 028_condition_design/s028_condition_design.py --list-tests
    python 028_condition_design/s028_condition_design.py --selftest
    python -m research_agent run 028 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import re
import statistics
import sys
import unicodedata
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（028_condition_design/），不是 Python 包。
# 加入项目根，使本文件独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 28
SLUG = "condition_design"

# 主产物名必须等于 spec_of(28).artifact_rel（在 _checks 里复核）。
ARTIFACT_MAIN = "028_conditions.json"
ARTIFACT_DETAIL_JSON = "028_condition_detail.json"
ARTIFACT_CONDITIONS_CSV = "028_conditions.csv"
ARTIFACT_ALLOCATION_CSV = "028_allocation.csv"
ARTIFACT_ALLOCATION_JSONL = "028_allocation.jsonl"
ARTIFACT_PAIRWISE_CSV = "028_pairwise.csv"
ARTIFACT_GRAPH_JSON = "028_condition_graph.json"
ARTIFACT_GRAPH_DOT = "028_condition_graph.dot"
ARTIFACT_GRAPH_SVG = "028_condition_graph.svg"
ARTIFACT_BALANCE_JSON = "028_balance.json"
ARTIFACT_METRICS_JSON = "028_metrics.json"
ARTIFACT_VERIFICATION = "028_verification.json"
ARTIFACT_SELFTEST = "028_self_test.json"
ARTIFACT_REPORT_MD = "028_condition_report.md"

INPUT_NAME = "028_input"
UPSTREAM_CONFOUNDER_STEP = 26
UPSTREAM_METRIC_STEP = 27

# 五种条件类型（真实规格要求覆盖）。
CONDITION_TYPES = frozenset({
    "negative_control", "baseline", "treatment", "ablation", "positive_control",
})
# 满足「至少含阴性/基线对照」的类型集合。
CONTROL_ANCHOR_TYPES = frozenset({"negative_control", "baseline"})
# 参与比较的非对照类型集合。
COMPARATIVE_TYPES = frozenset({"treatment", "ablation", "positive_control"})

# 因子角色枚举（保留 stratification/blocking/covariate 供设计输入标注）。
FACTOR_ROLES = frozenset({
    "independent", "control", "stratification", "blocking", "covariate",
})
# 从 026 上游识别混杂变量时允许的角色取值。
CONFOUNDER_ROLE_TOKENS = frozenset({
    "confounder", "confound", "confounding", "混杂", "混杂变量", "混杂因素",
    "confounding_variable",
})

# 方法学默认参数：均可通过 ctx.config_value(key, default) 覆盖。
DEFAULT_BLOCK_REPEATS = 2
DEFAULT_MIN_CONFOUNDER_NOTES = 1
DEFAULT_MIN_REASON_CHARS = 6
DEFAULT_BALANCE_TOLERANCE_RATIO = 0.15
DEFAULT_MIN_COMPARABLE_PAIRS = 1
DEFAULT_SEED_SALT = 1009

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_RESEARCH = "RESEARCHER_INPUT"

# 编译期正则。
CONDITION_ID_PATTERN = re.compile(r"^C\d{2,4}$")
FACTOR_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
LEVEL_VALUE_PATTERN = re.compile(r"^[A-Za-z0-9_.\-+]{1,40}$")
CONFOUNDER_ID_PATTERN = re.compile(r"^CF\d{2,4}$")
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
XML_ESCAPE_TABLE = str.maketrans({
    "&": "&amp;", "<": "&lt;", ">": "&gt;",
    '"': "&quot;", "'": "&apos;",
})

# 关系图边类型。
EDGE_SINGLE_FACTOR = "single_factor"
EDGE_CONTROL_ANCHOR = "control_anchor"
EDGE_MULTI_FACTOR = "multi_factor"

# 条件类型 -> SVG 填充色（真实映射，用于关系图节点着色）。
TYPE_COLORS = OrderedDict([
    ("negative_control", "#c0392b"),
    ("baseline", "#2c3e50"),
    ("treatment", "#2980b9"),
    ("ablation", "#8e44ad"),
    ("positive_control", "#27ae60"),
])
DEFAULT_NODE_COLOR = "#7f8c8d"

CONDITION_CSV_FIELDS = (
    "condition_id", "name", "type", "is_control_anchor", "purpose",
    "rationale", "factor_levels", "combination_key", "confounder_note_count",
    "confounder_ids", "allocated",
)
ALLOCATION_CSV_FIELDS = (
    "unit_id", "stratum", "block_index", "draw_index", "condition_id",
)
PAIRWISE_CSV_FIELDS = (
    "condition_a", "condition_b", "differing_factors", "differing_count",
    "comparable", "relation",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class ConditionSchemaError(ValueError):
    """条件记录不符合 schema（缺字段、类型非法、编号或组合键重复）。"""


class FactorSpaceError(ValueError):
    """因子空间非法（无因子、水平为空、因子名非法或组合键冲突）。"""


class ControlCoverageError(ValueError):
    """对照不齐全：既无阴性对照也无基线对照。"""


class ConfounderBindingError(ValueError):
    """条件缺少混杂排除说明，或其混杂 id 无法绑定到声明集合。"""


class AllocationError(ValueError):
    """随机化分配参数非法、序列不守恒或固定种子复跑不一致。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class Factor:
    """一个实验因子及其水平列表。"""

    name: str
    levels: list[str] = field(default_factory=list)
    role: str = "independent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "levels": list(self.levels),
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Factor":
        levels = payload.get("levels", [])
        if isinstance(levels, str):
            levels = [part.strip() for part in levels.split(",") if part.strip()]
        return cls(
            name=str(payload.get("name", "")),
            levels=[str(x) for x in levels],
            role=str(payload.get("role", "independent")),
        )

    @property
    def level_count(self) -> int:
        return len(self.levels)


@dataclass
class ConfounderNote:
    """一个条件排除某个混杂变量的说明（每个条件必填至少一条）。"""

    confounder_id: str
    reason: str = ""
    control_action: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "confounder_id": self.confounder_id,
            "reason": self.reason,
            "control_action": self.control_action,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfounderNote":
        return cls(
            confounder_id=str(payload.get("confounder_id", "")),
            reason=str(payload.get("reason", "")),
            control_action=str(payload.get("control_action", "")),
        )


@dataclass
class ConfounderDeclaration:
    """一个被声明的混杂变量（来源：026 上游或输入本地声明）。"""

    confounder_id: str
    name: str = ""
    control_strategy: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "confounder_id": self.confounder_id,
            "name": self.name,
            "control_strategy": self.control_strategy,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConfounderDeclaration":
        return cls(
            confounder_id=str(payload.get("confounder_id", "")),
            name=str(payload.get("name", "")),
            control_strategy=str(payload.get("control_strategy", "")),
            source=str(payload.get("source", "")),
        )


@dataclass
class Condition:
    """一个实验条件：编号 / 名称 / 类型 / 因子水平 / 目的 / 理由 / 混杂说明 / 分配数。"""

    condition_id: str
    name: str
    ctype: str
    factor_levels: dict[str, str] = field(default_factory=dict)
    purpose: str = ""
    rationale: str = ""
    confounder_notes: list[ConfounderNote] = field(default_factory=list)
    allocated: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "name": self.name,
            "type": self.ctype,
            "factor_levels": dict(sorted(self.factor_levels.items())),
            "purpose": self.purpose,
            "rationale": self.rationale,
            "confounder_notes": [n.to_dict() for n in self.confounder_notes],
            "allocated": int(self.allocated),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Condition":
        raw_notes = payload.get("confounder_notes", [])
        if isinstance(raw_notes, str):
            raw_notes = []
        notes = [
            ConfounderNote.from_dict(x) if isinstance(x, Mapping)
            else ConfounderNote(confounder_id=str(x))
            for x in raw_notes
        ]
        raw_levels = payload.get("factor_levels", {})
        levels = {str(k): str(v) for k, v in raw_levels.items()} \
            if isinstance(raw_levels, Mapping) else {}
        ctype = payload.get("type", payload.get("ctype", ""))
        return cls(
            condition_id=str(payload.get("condition_id", "")),
            name=str(payload.get("name", "")),
            ctype=str(ctype),
            factor_levels=levels,
            purpose=str(payload.get("purpose", "")),
            rationale=str(payload.get("rationale", "")),
            confounder_notes=notes,
            allocated=int(payload.get("allocated", 0) or 0),
        )

    @property
    def is_control_anchor(self) -> bool:
        return self.ctype in CONTROL_ANCHOR_TYPES


@dataclass
class PairwiseComparability:
    """两个条件的成对可比性判定结果。"""

    condition_a: str
    condition_b: str
    differing_factors: list[str] = field(default_factory=list)
    differing_count: int = 0
    comparable: bool = False
    relation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_a": self.condition_a,
            "condition_b": self.condition_b,
            "differing_factors": list(self.differing_factors),
            "differing_count": self.differing_count,
            "comparable": bool(self.comparable),
            "relation": self.relation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PairwiseComparability":
        diffs = payload.get("differing_factors", [])
        if isinstance(diffs, str):
            diffs = [part.strip() for part in diffs.split(",") if part.strip()]
        return cls(
            condition_a=str(payload.get("condition_a", "")),
            condition_b=str(payload.get("condition_b", "")),
            differing_factors=[str(x) for x in diffs],
            differing_count=int(payload.get("differing_count", 0) or 0),
            comparable=bool(payload.get("comparable", False)),
            relation=str(payload.get("relation", "")),
        )


@dataclass
class AllocationRecord:
    """一个样本单元的确定性分配记录。"""

    unit_id: str
    stratum: str
    block_index: int
    draw_index: int
    condition_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id,
            "stratum": self.stratum,
            "block_index": int(self.block_index),
            "draw_index": int(self.draw_index),
            "condition_id": self.condition_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AllocationRecord":
        return cls(
            unit_id=str(payload.get("unit_id", "")),
            stratum=str(payload.get("stratum", "")),
            block_index=int(payload.get("block_index", 0) or 0),
            draw_index=int(payload.get("draw_index", 0) or 0),
            condition_id=str(payload.get("condition_id", "")),
        )


@dataclass
class BalanceMetrics:
    """分配平衡性的真实复算结果（非主观打分）。"""

    total_units: int = 0
    per_condition: dict[str, int] = field(default_factory=dict)
    expected_per_condition: dict[str, float] = field(default_factory=dict)
    max_abs_deviation: float = 0.0
    chi_square: float = 0.0
    coefficient_of_variation: float = 0.0
    stratum_count: int = 0
    max_stratum_deviation: float = 0.0
    tolerance_ratio: float = 0.0
    allowed_deviation: float = 0.0
    block_size: int = 0
    within_tolerance: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_units": int(self.total_units),
            "per_condition": dict(self.per_condition),
            "expected_per_condition": dict(self.expected_per_condition),
            "max_abs_deviation": self.max_abs_deviation,
            "chi_square": self.chi_square,
            "coefficient_of_variation": self.coefficient_of_variation,
            "stratum_count": int(self.stratum_count),
            "max_stratum_deviation": self.max_stratum_deviation,
            "tolerance_ratio": self.tolerance_ratio,
            "allowed_deviation": self.allowed_deviation,
            "block_size": int(self.block_size),
            "within_tolerance": bool(self.within_tolerance),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BalanceMetrics":
        per = payload.get("per_condition", {})
        exp = payload.get("expected_per_condition", {})
        return cls(
            total_units=int(payload.get("total_units", 0) or 0),
            per_condition={str(k): int(v) for k, v in per.items()}
            if isinstance(per, Mapping) else {},
            expected_per_condition={str(k): float(v) for k, v in exp.items()}
            if isinstance(exp, Mapping) else {},
            max_abs_deviation=float(payload.get("max_abs_deviation", 0.0) or 0.0),
            chi_square=float(payload.get("chi_square", 0.0) or 0.0),
            coefficient_of_variation=float(
                payload.get("coefficient_of_variation", 0.0) or 0.0),
            stratum_count=int(payload.get("stratum_count", 0) or 0),
            max_stratum_deviation=float(
                payload.get("max_stratum_deviation", 0.0) or 0.0),
            tolerance_ratio=float(payload.get("tolerance_ratio", 0.0) or 0.0),
            allowed_deviation=float(payload.get("allowed_deviation", 0.0) or 0.0),
            block_size=int(payload.get("block_size", 0) or 0),
            within_tolerance=bool(payload.get("within_tolerance", False)),
        )


@dataclass
class ConditionGraph:
    """条件编号与对照关系图（节点 + 带类型的边）。"""

    nodes: list[str] = field(default_factory=list)
    edges: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": list(self.nodes),
            "edges": [dict(e) for e in self.edges],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionGraph":
        raw_edges = payload.get("edges", [])
        edges = [
            {str(k): str(v) for k, v in e.items()}
            for e in raw_edges if isinstance(e, Mapping)
        ]
        nodes = payload.get("nodes", [])
        return cls(
            nodes=[str(x) for x in nodes] if isinstance(nodes, (list, tuple)) else [],
            edges=edges,
        )

    @property
    def edge_count(self) -> int:
        return len(self.edges)


@dataclass
class ConditionMatrix:
    """本步骤的顶层结构化状态；to_dict/from_dict 保证完整往返。"""

    project_title: str = ""
    factors: list[Factor] = field(default_factory=list)
    conditions: list[Condition] = field(default_factory=list)
    confounder_declarations: list[ConfounderDeclaration] = field(default_factory=list)
    comparabilities: list[PairwiseComparability] = field(default_factory=list)
    allocation: list[AllocationRecord] = field(default_factory=list)
    balance: BalanceMetrics = field(default_factory=BalanceMetrics)
    graph: ConditionGraph = field(default_factory=ConditionGraph)
    total_sample_size: int = 0
    seed: int = 0
    stratum_labels: list[str] = field(default_factory=list)
    stratum_sizes: dict[str, int] = field(default_factory=dict)
    weights: dict[str, int] = field(default_factory=dict)
    block_repeats: int = DEFAULT_BLOCK_REPEATS
    allocation_spec: dict[str, Any] = field(default_factory=dict)
    factor_space: dict[str, Any] = field(default_factory=dict)
    control_coverage: dict[str, Any] = field(default_factory=dict)
    binding_report: dict[str, Any] = field(default_factory=dict)
    pairwise_summary: dict[str, Any] = field(default_factory=dict)
    conservation: dict[str, Any] = field(default_factory=dict)
    allocation_fingerprint: str = ""
    schema_issues: list[dict[str, str]] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    upstream_status: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "factors": [f.to_dict() for f in self.factors],
            "conditions": [c.to_dict() for c in self.conditions],
            "confounder_declarations": [d.to_dict()
                                        for d in self.confounder_declarations],
            "comparabilities": [p.to_dict() for p in self.comparabilities],
            "allocation": [r.to_dict() for r in self.allocation],
            "balance": self.balance.to_dict(),
            "graph": self.graph.to_dict(),
            "total_sample_size": int(self.total_sample_size),
            "seed": int(self.seed),
            "stratum_labels": list(self.stratum_labels),
            "stratum_sizes": dict(self.stratum_sizes),
            "weights": dict(self.weights),
            "block_repeats": int(self.block_repeats),
            "allocation_spec": dict(self.allocation_spec),
            "factor_space": dict(self.factor_space),
            "control_coverage": dict(self.control_coverage),
            "binding_report": dict(self.binding_report),
            "pairwise_summary": dict(self.pairwise_summary),
            "conservation": dict(self.conservation),
            "allocation_fingerprint": self.allocation_fingerprint,
            "schema_issues": [dict(i) for i in self.schema_issues],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
            "upstream_status": dict(self.upstream_status),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConditionMatrix":
        def objects(key: str, klass: Any) -> list[Any]:
            raw = payload.get(key, [])
            return [klass.from_dict(x) for x in raw
                    if isinstance(x, Mapping)] if isinstance(raw, (list, tuple)) else []

        balance_raw = payload.get("balance")
        graph_raw = payload.get("graph")
        return cls(
            project_title=str(payload.get("project_title", "")),
            factors=objects("factors", Factor),
            conditions=objects("conditions", Condition),
            confounder_declarations=objects(
                "confounder_declarations", ConfounderDeclaration),
            comparabilities=objects("comparabilities", PairwiseComparability),
            allocation=objects("allocation", AllocationRecord),
            balance=BalanceMetrics.from_dict(balance_raw)
            if isinstance(balance_raw, Mapping) else BalanceMetrics(),
            graph=ConditionGraph.from_dict(graph_raw)
            if isinstance(graph_raw, Mapping) else ConditionGraph(),
            total_sample_size=int(payload.get("total_sample_size", 0) or 0),
            seed=int(payload.get("seed", 0) or 0),
            stratum_labels=[str(x) for x in payload.get("stratum_labels", [])]
            if isinstance(payload.get("stratum_labels", []), (list, tuple)) else [],
            stratum_sizes={str(k): int(v) for k, v in
                           payload.get("stratum_sizes", {}).items()}
            if isinstance(payload.get("stratum_sizes", {}), Mapping) else {},
            weights={str(k): int(v) for k, v in
                     payload.get("weights", {}).items()}
            if isinstance(payload.get("weights", {}), Mapping) else {},
            block_repeats=int(payload.get("block_repeats", DEFAULT_BLOCK_REPEATS) or 0),
            allocation_spec=dict(payload.get("allocation_spec", {}))
            if isinstance(payload.get("allocation_spec", {}), Mapping) else {},
            factor_space=dict(payload.get("factor_space", {}))
            if isinstance(payload.get("factor_space", {}), Mapping) else {},
            control_coverage=dict(payload.get("control_coverage", {}))
            if isinstance(payload.get("control_coverage", {}), Mapping) else {},
            binding_report=dict(payload.get("binding_report", {}))
            if isinstance(payload.get("binding_report", {}), Mapping) else {},
            pairwise_summary=dict(payload.get("pairwise_summary", {}))
            if isinstance(payload.get("pairwise_summary", {}), Mapping) else {},
            conservation=dict(payload.get("conservation", {}))
            if isinstance(payload.get("conservation", {}), Mapping) else {},
            allocation_fingerprint=str(payload.get("allocation_fingerprint", "")),
            schema_issues=[dict(i) for i in payload.get("schema_issues", [])
                           if isinstance(i, Mapping)]
            if isinstance(payload.get("schema_issues", []), (list, tuple)) else [],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            config=dict(payload.get("config", {}))
            if isinstance(payload.get("config", {}), Mapping) else {},
            upstream_status=dict(payload.get("upstream_status", {}))
            if isinstance(payload.get("upstream_status", {}), Mapping) else {},
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化 / 标识 / 确定性工具函数
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解并去掉组合符号，用于稳定键比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_token(text: str) -> str:
    """折叠空白并小写化，用于标签与关系键。"""
    return normalize_whitespace(fold_unicode(text)).lower()


def slugify(text: str, *, max_length: int = 60) -> str:
    """把任意文本折叠成安全标识符片段。"""
    folded = fold_unicode(text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def validate_condition_id(cid: str) -> bool:
    return bool(CONDITION_ID_PATTERN.match(str(cid)))


def validate_factor_name(name: str) -> bool:
    return bool(FACTOR_NAME_PATTERN.match(str(name)))


def validate_level_value(value: str) -> bool:
    return bool(LEVEL_VALUE_PATTERN.match(str(value)))


def validate_confounder_id(cid: str) -> bool:
    return bool(CONFOUNDER_ID_PATTERN.match(str(cid)))


def stable_hash(text: str) -> int:
    """FNV-1a 64 位稳定哈希，用于确定性指纹（相同输入跨进程一致）。"""
    h = 0xCBF29CE484222325
    for byte in str(text).encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def derive_seed(master: int, *parts: Any) -> int:
    """从主种子与分层标签派生独立子种子（SHA-256，确定性、与层顺序解耦）。"""
    material = str(int(master)) + "|" + "|".join(str(p) for p in parts)
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def xml_escape(text: str) -> str:
    """对 XML/SVG 里的特殊字符做转义。"""
    return str(text).translate(XML_ESCAPE_TABLE)


# ---------------------------------------------------------------------------
# 4. 核心算法（全组合、去重、可比性、关系图、随机化、守恒、平衡复算）
# ---------------------------------------------------------------------------


def combination_key(factor_levels: Mapping[str, str]) -> str:
    """把因子水平组合折叠成稳定键（按因子名排序）。"""
    return "|".join(
        f"{name}={factor_levels[name]}" for name in sorted(factor_levels)
    )


def enumerate_factor_combinations(factors: Sequence[Factor]) -> list[dict[str, str]]:
    """因子水平全组合枚举（笛卡尔积），顺序由输入因子/水平顺序确定。"""
    if not factors:
        raise FactorSpaceError("因子列表为空，无法枚举组合")
    for factor in factors:
        if not factor.levels:
            raise FactorSpaceError(f"因子 {factor.name} 无水平")
    names = [f.name for f in factors]
    level_lists = [list(f.levels) for f in factors]
    combinations: list[dict[str, str]] = []
    for values in itertools.product(*level_lists):
        combinations.append(dict(zip(names, [str(v) for v in values])))
    return combinations


def dedupe_combinations(
        combinations: Sequence[Mapping[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
    """按稳定键去重组合，返回（唯一组合列表、被移除的键列表）。"""
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    removed: list[str] = []
    for combo in combinations:
        key = combination_key(combo)
        if key in seen:
            removed.append(key)
        else:
            seen.add(key)
            unique.append(dict(sorted(combo.items())))
    return unique, removed


def design_space_coverage(factors: Sequence[Factor],
                          conditions: Sequence[Condition]) -> dict[str, Any]:
    """枚举设计空间并统计实际采用的条件组合覆盖率（真实复算）。"""
    combos = enumerate_factor_combinations(factors)
    unique, removed = dedupe_combinations(combos)
    space = {combination_key(c) for c in unique}
    adopted_keys = [combination_key(c.factor_levels) for c in conditions]
    adopted_unique = sorted(set(adopted_keys))
    covered = [k for k in adopted_unique if k in space]
    coverage = len(covered) / len(space) if space else 0.0
    return {
        "enumerated_raw": len(combos),
        "total_combinations": len(unique),
        "duplicate_removed": len(removed),
        "removed_keys": removed,
        "adopted_conditions": len(conditions),
        "adopted_unique_keys": len(adopted_unique),
        "duplicate_condition_keys": len(adopted_keys) - len(adopted_unique),
        "adopted_in_space": len(covered),
        "coverage": coverage,
        "space_keys": sorted(space),
    }


def differing_factors(levels_a: Mapping[str, str],
                      levels_b: Mapping[str, str]) -> list[str]:
    """返回两个条件之间水平值不同的因子名（按名排序）。"""
    keys = sorted(set(levels_a) | set(levels_b))
    return [k for k in keys if levels_a.get(k) != levels_b.get(k)]


def hamming_factor_distance(levels_a: Mapping[str, str],
                            levels_b: Mapping[str, str]) -> int:
    """两条件的因子差异数（Hamming 距离）。"""
    return len(differing_factors(levels_a, levels_b))


def pairwise_comparabilities(conditions: Sequence[Condition]) -> list[PairwiseComparability]:
    """对所有 C(n,2) 对做「仅单一因子差异」的成对可比性判定。"""
    results: list[PairwiseComparability] = []
    for cond_a, cond_b in itertools.combinations(conditions, 2):
        diffs = differing_factors(cond_a.factor_levels, cond_b.factor_levels)
        comparable = len(diffs) == 1
        a_control = cond_a.ctype in CONTROL_ANCHOR_TYPES
        b_control = cond_b.ctype in CONTROL_ANCHOR_TYPES
        if comparable and (a_control or b_control):
            relation = EDGE_CONTROL_ANCHOR
        elif comparable:
            relation = EDGE_SINGLE_FACTOR
        else:
            relation = EDGE_MULTI_FACTOR
        results.append(PairwiseComparability(
            condition_a=cond_a.condition_id,
            condition_b=cond_b.condition_id,
            differing_factors=diffs,
            differing_count=len(diffs),
            comparable=comparable,
            relation=relation,
        ))
    return results


def build_condition_graph(conditions: Sequence[Condition],
                          comparabilities: Sequence[PairwiseComparability]) -> ConditionGraph:
    """构建条件编号与对照关系图：节点=条件，边=单因子可比/对照锚点。"""
    nodes = [c.condition_id for c in conditions]
    control_ids = {c.condition_id for c in conditions
                   if c.ctype in CONTROL_ANCHOR_TYPES}
    edges: list[dict[str, str]] = []
    for pair in comparabilities:
        if pair.relation == EDGE_MULTI_FACTOR:
            continue
        factor = pair.differing_factors[0] if pair.differing_factors else ""
        if pair.relation == EDGE_CONTROL_ANCHOR:
            source = pair.condition_a if pair.condition_a in control_ids \
                else pair.condition_b
            target = pair.condition_b if source == pair.condition_a \
                else pair.condition_a
            edges.append({
                "from": source, "to": target,
                "kind": EDGE_CONTROL_ANCHOR, "factor": factor,
            })
        else:
            edges.append({
                "from": pair.condition_a, "to": pair.condition_b,
                "kind": EDGE_SINGLE_FACTOR, "factor": factor,
            })
    return ConditionGraph(nodes=nodes, edges=edges)


def validate_control_coverage(conditions: Sequence[Condition]) -> dict[str, Any]:
    """对照齐全校验：至少 1 个阴性或基线对照，并统计五类是否齐全。"""
    types_present = sorted({c.ctype for c in conditions})
    controls = [c for c in conditions if c.ctype in CONTROL_ANCHOR_TYPES]
    has_negative = any(c.ctype == "negative_control" for c in conditions)
    has_baseline = any(c.ctype == "baseline" for c in conditions)
    has_positive = any(c.ctype == "positive_control" for c in conditions)
    return {
        "control_count": len(controls),
        "control_ids": [c.condition_id for c in controls],
        "has_negative_control": has_negative,
        "has_baseline": has_baseline,
        "has_positive_control": has_positive,
        "has_negative_or_baseline": has_negative or has_baseline,
        "types_present": types_present,
        "all_five_types": set(CONDITION_TYPES).issubset(set(types_present)),
        "ok": (has_negative or has_baseline) and bool(controls),
    }


def bind_confounder_notes(conditions: Sequence[Condition],
                          declarations: Sequence[ConfounderDeclaration],
                          upstream_available: bool,
                          min_notes: int,
                          min_reason: int) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """校验每个条件的混杂排除说明必填，并绑定到声明的混杂变量集合。

    upstream_available=False 时绑定层级如实标为本地声明 + 上游缺失。
    """
    declared = {d.confounder_id: d for d in declarations}
    binding_level = ("BOUND_TO_UPSTREAM_026" if upstream_available
                     else "BOUND_TO_INPUT_DECLARED_UPSTREAM_026_MISSING")
    issues: list[dict[str, str]] = []
    per_condition: dict[str, Any] = {}
    unresolved: list[dict[str, Any]] = []
    for cond in conditions:
        notes = cond.confounder_notes
        if len(notes) < min_notes:
            issues.append({
                "path": f"conditions[{cond.condition_id}].confounder_notes",
                "message": f"混杂排除说明少于要求的 {min_notes} 条",
                "level": "error",
            })
        for index, note in enumerate(notes):
            if note.confounder_id not in declared:
                unresolved.append({
                    "condition_id": cond.condition_id,
                    "confounder_id": note.confounder_id,
                    "index": index,
                })
                issues.append({
                    "path": f"conditions[{cond.condition_id}].confounder_notes[{index}]",
                    "message": f"混杂 id {note.confounder_id} 未绑定到声明集合",
                    "level": "error",
                })
            if len(note.reason.strip()) < min_reason:
                issues.append({
                    "path": f"conditions[{cond.condition_id}].confounder_notes[{index}].reason",
                    "message": f"排除理由短于 {min_reason} 字符，说明不充分",
                    "level": "error",
                })
        per_condition[cond.condition_id] = {
            "note_count": len(notes),
            "confounder_ids": [n.confounder_id for n in notes],
        }
    report = {
        "binding_level": binding_level,
        "upstream_026_available": bool(upstream_available),
        "declared_confounder_count": len(declared),
        "declared_confounder_ids": sorted(declared),
        "per_condition": per_condition,
        "unresolved_bindings": unresolved,
        "unresolved_count": len(unresolved),
        "min_notes_required": int(min_notes),
        "min_reason_chars": int(min_reason),
        "all_bound": not unresolved and bool(declared),
    }
    return report, issues


def allocate_quotas(total: int, weights: Mapping[str, int],
                    ordered_ids: Sequence[str]) -> dict[str, int]:
    """最大余数法（Hare quota）整数配额分配，结果严格守恒 sum == total。"""
    if total < 0:
        raise AllocationError("总样本数不能为负")
    positive = {cid: max(0, int(weights.get(cid, 0))) for cid in ordered_ids}
    weight_sum = sum(positive.values())
    if weight_sum <= 0:
        raise AllocationError("权重之和必须为正")
    raw = {cid: total * positive[cid] / weight_sum for cid in ordered_ids}
    base = {cid: math.floor(raw[cid]) for cid in ordered_ids}
    fraction = {cid: raw[cid] - base[cid] for cid in ordered_ids}
    left = total - sum(base.values())
    order = sorted(ordered_ids, key=lambda cid: (-fraction[cid], cid))
    for cid in order[:left]:
        base[cid] += 1
    if sum(base.values()) != total:
        raise AllocationError("最大余数法未守恒")
    return base


def permuted_block_labels(condition_ids: Sequence[str],
                          weights: Mapping[str, int],
                          n_units: int,
                          block_repeats: int,
                          rng: random.Random) -> list[str]:
    """区组随机化：每个完整区组内各条件按权重固定出现，区组内顺序随机置换。

    不足一个完整区组的尾部，从置换后的整区组中截取余数个标签，保证长度守恒。
    """
    if n_units < 0:
        raise AllocationError("分层样本数不能为负")
    ordered = sorted(condition_ids)
    template: list[str] = []
    for cid in ordered:
        template.extend([cid] * max(0, int(weights.get(cid, 0))))
    if not template:
        raise AllocationError("区组模板为空：没有任何正权重条件")
    repeats = max(1, int(block_repeats))
    full_block = template * repeats
    block_size = len(full_block)
    n_full = n_units // block_size
    remainder = n_units % block_size
    labels: list[str] = []
    for _ in range(n_full):
        block = list(full_block)
        rng.shuffle(block)
        labels.extend(block)
    if remainder > 0:
        trailing = list(full_block)
        rng.shuffle(trailing)
        labels.extend(trailing[:remainder])
    if len(labels) != n_units:
        raise AllocationError("区组序列长度不等于该层样本数")
    return labels


def stratum_units(total: int, stratum_labels: Sequence[str],
                  stratum_sizes: Mapping[str, int] | None = None
                  ) -> "OrderedDict[str, int]":
    """把总样本数守恒地划分到各分层：按显式配额或均匀最大余数法。"""
    labels = list(stratum_labels) or ["all"]
    result: "OrderedDict[str, int]" = OrderedDict()
    if stratum_sizes:
        missing = [label for label in labels if label not in stratum_sizes]
        if missing:
            raise AllocationError(f"分层配额缺层：{missing}")
        for label in labels:
            result[label] = int(stratum_sizes[label])
        if sum(result.values()) != total:
            raise AllocationError("分层配额之和不等于总样本数")
        return result
    quotas = allocate_quotas(total, {label: 1 for label in labels}, labels)
    for label in labels:
        result[label] = quotas[label]
    return result


def deterministic_allocation(spec: Mapping[str, Any]) -> tuple[
        list[AllocationRecord], dict[str, int], "OrderedDict[str, int]", int]:
    """确定性分层区组随机化分配（固定种子、可复现、严格守恒）。

    spec 字段：total / seed / condition_ids / weights / strata /
    block_repeats / 可选 stratum_sizes。
    返回（逐单元记录、各条件计数、各层计数、完整区组大小）。
    """
    total = int(spec["total"])
    seed = int(spec["seed"])
    condition_ids = list(spec["condition_ids"])
    weights = dict(spec["weights"])
    strata = list(spec.get("strata") or ["all"])
    block_repeats = int(spec.get("block_repeats", DEFAULT_BLOCK_REPEATS))
    size_hint = spec.get("stratum_sizes")
    sizes = stratum_units(total, strata, size_hint)
    ordered_cids = sorted(condition_ids)
    template_len = sum(max(0, int(weights.get(cid, 0))) for cid in ordered_cids)
    block_size = max(1, template_len * max(1, block_repeats))
    records: list[AllocationRecord] = []
    per_condition: Counter[str] = Counter()
    unit_counter = 0
    for label in strata:
        n_s = sizes[label]
        layer_seed = derive_seed(seed, "stratum", label)
        rng = random.Random(layer_seed)
        labels = permuted_block_labels(
            condition_ids, weights, n_s, block_repeats, rng)
        for draw_index, cid in enumerate(labels):
            unit_counter += 1
            records.append(AllocationRecord(
                unit_id=f"U{unit_counter:04d}",
                stratum=label,
                block_index=draw_index // block_size,
                draw_index=draw_index,
                condition_id=cid,
            ))
            per_condition[cid] += 1
    if unit_counter != total:
        raise AllocationError("分配单元数不等于总样本数")
    return records, dict(per_condition), sizes, block_size


def allocation_conservation(records: Sequence[AllocationRecord],
                            total: int,
                            condition_ids: Sequence[str]) -> dict[str, Any]:
    """守恒校验：记录数 == 总数，且各条件分配数之和 == 总数（目标一致）。"""
    per = Counter(r.condition_id for r in records)
    ordered = sorted(condition_ids)
    per_condition = {cid: int(per.get(cid, 0)) for cid in ordered}
    observed_sum = sum(per_condition.values())
    return {
        "records_count": len(records),
        "total_sample_size": int(total),
        "per_condition": per_condition,
        "observed_sum": observed_sum,
        "all_in_declared_conditions": all(
            r.condition_id in set(ordered) for r in records),
        "ok": (len(records) == total and observed_sum == total
               and all(r.condition_id in set(ordered) for r in records)),
    }


def allocation_fingerprint_of(records: Sequence[AllocationRecord]) -> str:
    """把分配序列折叠成 16 进制指纹，用于复跑一致性比对。"""
    material = "\n".join(
        f"{r.unit_id}:{r.stratum}:{r.block_index}:{r.draw_index}:{r.condition_id}"
        for r in records
    )
    return f"{stable_hash(material):016x}"


def chi_square_goodness_of_fit(observed: Sequence[float],
                               expected: Sequence[float]) -> float:
    """皮尔逊卡方拟合优度统计量 Σ (o-e)^2 / e（纯 Python，零期望项跳过）。"""
    if len(observed) != len(expected):
        raise AllocationError("观测与期望序列长度不一致")
    total = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        total += (float(o) - float(e)) ** 2 / float(e)
    return total


def balance_metrics(records: Sequence[AllocationRecord],
                    condition_ids: Sequence[str],
                    weights: Mapping[str, int],
                    total: int,
                    tolerance_ratio: float,
                    block_size: int,
                    stratum_sizes: Mapping[str, int]) -> BalanceMetrics:
    """分配平衡性复算：整体偏差、卡方统计量、变异系数、分层内最大偏差。"""
    ordered = sorted(condition_ids)
    observed_counter = Counter(r.condition_id for r in records)
    weight_sum = sum(max(0, int(weights.get(cid, 0))) for cid in ordered)
    expected = {cid: (total * max(0, int(weights.get(cid, 0))) / weight_sum
                      if weight_sum > 0 else 0.0)
                for cid in ordered}
    obs = [observed_counter.get(cid, 0) for cid in ordered]
    exp = [expected[cid] for cid in ordered]
    chi2 = chi_square_goodness_of_fit(obs, exp)
    deviations = [abs(o - e) for o, e in zip(obs, exp)]
    max_dev = max(deviations) if deviations else 0.0
    mean = statistics.mean(obs) if obs else 0.0
    stdev = statistics.pstdev(obs) if len(obs) > 1 else 0.0
    cv = (stdev / mean) if mean else 0.0
    per_stratum: dict[str, Counter[str]] = {}
    for record in records:
        per_stratum.setdefault(record.stratum, Counter())[record.condition_id] += 1
    max_stratum_dev = 0.0
    for label, counts in per_stratum.items():
        n_s = sum(counts.values())
        for cid in ordered:
            exp_s = (n_s * max(0, int(weights.get(cid, 0))) / weight_sum
                     if weight_sum > 0 else 0.0)
            max_stratum_dev = max(
                max_stratum_dev, abs(counts.get(cid, 0) - exp_s))
    allowed = tolerance_ratio * mean
    within = (max_dev <= max(allowed, 0.0)) and (max_dev <= max(1, block_size))
    return BalanceMetrics(
        total_units=int(total),
        per_condition={cid: int(observed_counter.get(cid, 0)) for cid in ordered},
        expected_per_condition=expected,
        max_abs_deviation=max_dev,
        chi_square=chi2,
        coefficient_of_variation=cv,
        stratum_count=len(stratum_sizes) if stratum_sizes else len(per_stratum),
        max_stratum_deviation=max_stratum_dev,
        tolerance_ratio=tolerance_ratio,
        allowed_deviation=allowed,
        block_size=int(block_size),
        within_tolerance=bool(within),
    )


def recompute_allocation(spec: Mapping[str, Any]) -> str:
    """给定同一 spec 重跑一次分配，返回序列指纹（供复现性自检/验收比对）。"""
    records, _, _, _ = deterministic_allocation(spec)
    return allocation_fingerprint_of(records)


DEFAULT_RANDOMIZATION_SEED = 20261115


# ---------------------------------------------------------------------------
# 5. 配置、输入装载与结构化（唯一入口 ctx.require_input + 可选上游 026/027）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """把方法学参数从 ctx.config_value() 取出（可被项目 config.json 覆盖）。"""
    return {
        "block_repeats": int(ctx.config_value(
            "condition_block_repeats", DEFAULT_BLOCK_REPEATS)),
        "min_confounder_notes": int(ctx.config_value(
            "condition_min_notes", DEFAULT_MIN_CONFOUNDER_NOTES)),
        "min_reason_chars": int(ctx.config_value(
            "condition_min_reason_chars", DEFAULT_MIN_REASON_CHARS)),
        "balance_tolerance_ratio": float(ctx.config_value(
            "condition_balance_tolerance", DEFAULT_BALANCE_TOLERANCE_RATIO)),
        "min_comparable_pairs": int(ctx.config_value(
            "condition_min_comparable_pairs", DEFAULT_MIN_COMPARABLE_PAIRS)),
        "framework_seed": int(ctx.seed),
    }


def _coerce_factors(raw: Any) -> list[Factor]:
    """解析并严格校验因子数组。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise FactorSpaceError("factors 必须是非空数组")
    factors: list[Factor] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise FactorSpaceError(f"factors[{index}] 不是对象")
        factor = Factor.from_dict(item)
        if not validate_factor_name(factor.name):
            raise FactorSpaceError(f"因子名非法：{factor.name!r}")
        if factor.name in seen:
            raise FactorSpaceError(f"因子名重复：{factor.name}")
        seen.add(factor.name)
        if not factor.levels:
            raise FactorSpaceError(f"因子 {factor.name} 无水平")
        normalized_levels: list[str] = []
        for level in factor.levels:
            if not validate_level_value(level):
                raise FactorSpaceError(
                    f"因子 {factor.name} 的水平值非法：{level!r}")
            normalized_levels.append(str(level))
        if len(set(normalized_levels)) != len(normalized_levels):
            raise FactorSpaceError(f"因子 {factor.name} 含重复水平")
        factor.levels = normalized_levels
        if factor.role not in FACTOR_ROLES:
            factor.role = "independent"
        factors.append(factor)
    return factors


def _coerce_conditions(raw: Any, factors: Sequence[Factor]) -> list[Condition]:
    """解析条件数组：编号唯一、类型合法、因子水平落在声明空间内、组合键唯一。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise ConditionSchemaError("conditions 必须是非空数组")
    factor_names = [f.name for f in factors]
    level_sets = {f.name: set(f.levels) for f in factors}
    conditions: list[Condition] = []
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ConditionSchemaError(f"conditions[{index}] 不是对象")
        normalized = dict(item)
        if "id" in normalized and "condition_id" not in normalized:
            normalized["condition_id"] = normalized["id"]
        cond = Condition.from_dict(normalized)
        if not validate_condition_id(cond.condition_id):
            raise ConditionSchemaError(
                f"条件编号非法（应形如 C01）：{cond.condition_id!r}")
        if cond.condition_id in seen_ids:
            raise ConditionSchemaError(f"条件编号重复：{cond.condition_id}")
        seen_ids.add(cond.condition_id)
        if cond.ctype not in CONDITION_TYPES:
            raise ConditionSchemaError(
                f"条件 {cond.condition_id} 类型非法：{cond.ctype!r}")
        if set(cond.factor_levels) != set(factor_names):
            raise ConditionSchemaError(
                f"条件 {cond.condition_id} 的因子集合与因子空间不一致")
        for name, level in cond.factor_levels.items():
            if level not in level_sets[name]:
                raise ConditionSchemaError(
                    f"条件 {cond.condition_id} 的因子 {name} 水平 {level!r} 不在声明水平内")
        key = combination_key(cond.factor_levels)
        if key in seen_keys:
            raise ConditionSchemaError(
                f"条件组合键重复（两个条件全因子相同）：{key}")
        seen_keys.add(key)
        conditions.append(cond)
    return conditions


def _coerce_strata(raw: Any) -> list[str]:
    """把分层配置折叠成层标签列表：支持 dict{因子:水平列表} 或 list 或单字符串。"""
    if raw is None:
        return ["all"]
    if isinstance(raw, Mapping):
        names: list[str] = []
        level_lists: list[list[str]] = []
        for key, value in raw.items():
            names.append(str(key))
            if isinstance(value, (list, tuple)):
                level_lists.append([str(x) for x in value])
            elif isinstance(value, str):
                level_lists.append(
                    [x.strip() for x in value.split(",") if x.strip()])
            else:
                level_lists.append([str(value)])
        labels: list[str] = []
        for combo in itertools.product(*level_lists):
            labels.append("/".join(
                f"{name}={level}" for name, level in zip(names, combo)))
        return labels or ["all"]
    if isinstance(raw, (list, tuple)):
        labels = []
        for item in raw:
            if isinstance(item, Mapping):
                name = str(item.get("name", "stratum"))
                levels = item.get("levels", [])
                if isinstance(levels, str):
                    levels = [x.strip() for x in levels.split(",") if x.strip()]
                for level in levels:
                    labels.append(f"{name}={level}")
            else:
                labels.append(str(item))
        return labels or ["all"]
    return [str(raw)]


def _coerce_weights(raw: Any, condition_ids: Sequence[str]) -> dict[str, int]:
    """条件分配权重；缺省按均匀 1:1:... 处理。"""
    if isinstance(raw, Mapping):
        weights = {cid: max(0, int(raw.get(cid, 0) or 0))
                   for cid in condition_ids}
    else:
        weights = {cid: 1 for cid in condition_ids}
    if sum(weights.values()) <= 0:
        raise AllocationError("条件权重之和必须为正")
    return weights


def _coerce_stratum_sizes(raw: Any, strata: Sequence[str],
                          total: int) -> dict[str, int]:
    """可选显式分层配额；缺省返回空字典（由均匀最大余数法决定）。"""
    if not isinstance(raw, Mapping) or not raw:
        return {}
    sizes = {label: int(raw.get(label, 0) or 0) for label in strata}
    if any(value < 0 for value in sizes.values()):
        raise AllocationError("分层配额不能为负")
    if sum(sizes.values()) != total:
        raise AllocationError("显式分层配额之和不等于总样本数")
    return sizes


def _parse_input_confounders(raw: Any) -> list[ConfounderDeclaration]:
    """解析输入里声明的混杂变量（source=INPUT_DECLARED）。"""
    out: list[ConfounderDeclaration] = []
    if not isinstance(raw, (list, tuple)):
        return out
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get("confounder_id", item.get("id", ""))).strip()
        if not cid:
            continue
        out.append(ConfounderDeclaration(
            confounder_id=cid,
            name=str(item.get("name", "")),
            control_strategy=str(item.get(
                "control_strategy", item.get("control", ""))),
            source="INPUT_DECLARED",
        ))
    return out


def _parse_upstream_confounders(payload: Any) -> list[ConfounderDeclaration]:
    """从 026 上游产物里识别混杂变量（兼容多种字段名），去重后返回。"""
    candidates: list[Any] = []
    if isinstance(payload, Mapping):
        for key in ("variables", "confounders", "confounder_variables", "items"):
            value = payload.get(key)
            if isinstance(value, (list, tuple)):
                candidates = list(value)
                break
        if not candidates and isinstance(payload.get("data"), (list, tuple)):
            candidates = list(payload["data"])
    elif isinstance(payload, (list, tuple)):
        candidates = list(payload)
    out: list[ConfounderDeclaration] = []
    for item in candidates:
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get(
            "confounder_id", item.get("id", item.get("variable_id", "")))).strip()
        role = normalize_token(str(item.get("role", item.get("type", ""))))
        is_confounder = (role in CONFOUNDER_ROLE_TOKENS
                         or "confound" in role or "混杂" in role)
        if not cid:
            continue
        if not is_confounder and not validate_confounder_id(cid):
            continue
        out.append(ConfounderDeclaration(
            confounder_id=cid,
            name=str(item.get("name", "")),
            control_strategy=str(item.get(
                "control_strategy", item.get("control", ""))),
            source="UPSTREAM_026",
        ))
    seen: set[str] = set()
    unique: list[ConfounderDeclaration] = []
    for decl in out:
        if decl.confounder_id not in seen:
            seen.add(decl.confounder_id)
            unique.append(decl)
    return unique


def _resolve_confounder_declarations(
        payload: Mapping[str, Any],
        upstream_status: dict[str, Any],
        upstream_payload: Any) -> list[ConfounderDeclaration]:
    """优先用 026 上游混杂变量；不可用时回退到输入声明，并如实记录来源。"""
    if upstream_payload is not None:
        parsed = _parse_upstream_confounders(upstream_payload)
        if parsed:
            upstream_status["confounder_source"] = "UPSTREAM_026"
            return parsed
    parsed_input = _parse_input_confounders(payload.get("confounders", []))
    if not parsed_input:
        raise ConfounderBindingError(
            "既无 026 上游混杂变量，也无输入声明的混杂变量，无法绑定混杂说明")
    upstream_status["confounder_source"] = "INPUT_DECLARED"
    return parsed_input


def build_matrix_from_payload(payload: Mapping[str, Any],
                              config: Mapping[str, Any],
                              upstream_status: Mapping[str, Any],
                              upstream_payload: Any = None,
                              data_origin: str = DATA_ORIGIN_SYNTHETIC
                              ) -> ConditionMatrix:
    """把输入 dict 结构化为初步 ConditionMatrix（纯函数，可供自测直接调用）。"""
    if not isinstance(payload, dict):
        raise ConditionSchemaError("028_input.json 顶层必须是对象")
    factors = _coerce_factors(payload.get("factors"))
    conditions = _coerce_conditions(payload.get("conditions"), factors)
    declarations = _resolve_confounder_declarations(
        payload, dict(upstream_status), upstream_payload)
    randomization = payload.get("randomization", {})
    if not isinstance(randomization, Mapping):
        raise AllocationError("randomization 必须是对象")
    total = int(randomization.get("total_sample_size", 0) or 0)
    if total <= 0:
        raise AllocationError("total_sample_size 必须为正整数")
    seed = int(randomization.get(
        "seed", config.get("framework_seed", DEFAULT_RANDOMIZATION_SEED)))
    strata = _coerce_strata(randomization.get("strata"))
    condition_ids = [c.condition_id for c in conditions]
    weights = _coerce_weights(randomization.get("weights"), condition_ids)
    block_repeats = int(randomization.get(
        "block_repeats", config.get("block_repeats", DEFAULT_BLOCK_REPEATS)))
    if block_repeats < 1:
        raise AllocationError("block_repeats 必须 >= 1")
    stratum_sizes = _coerce_stratum_sizes(
        randomization.get("stratum_sizes"), strata, total)
    return ConditionMatrix(
        project_title=normalize_whitespace(str(payload.get("project_title", ""))),
        factors=factors,
        conditions=conditions,
        confounder_declarations=declarations,
        total_sample_size=total,
        seed=seed,
        stratum_labels=strata,
        stratum_sizes=stratum_sizes,
        weights=weights,
        block_repeats=block_repeats,
        data_origin=data_origin,
        notice=normalize_whitespace(str(payload.get("notice", ""))),
        config=dict(config),
        upstream_status=dict(upstream_status),
    )


def load_condition_spec(ctx: Any, config: Mapping[str, Any]) -> ConditionMatrix:
    """装载真实输入，并尝试读取可选上游 026/027（缺失如实记录，不兜底造数）。"""
    payload = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    upstream_status: dict[str, Any] = {
        "upstream_026": "absent",
        "upstream_027": "absent",
        "confounder_source": "",
        "detail": "",
    }
    upstream_payload: Any = None
    view26 = ctx.upstream(UPSTREAM_CONFOUNDER_STEP, optional=True)
    if view26 is not None:
        upstream_status["upstream_026"] = "present"
        try:
            upstream_payload = view26.json()
        except (ValueError, OSError, TypeError) as exc:
            upstream_status["upstream_026"] = "unreadable"
            upstream_status["detail"] = f"{type(exc).__name__}: {exc}"
    view27 = ctx.upstream(UPSTREAM_METRIC_STEP, optional=True)
    if view27 is not None:
        upstream_status["upstream_027"] = "present"
    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_RESEARCH
    return build_matrix_from_payload(
        payload, config, upstream_status, upstream_payload, origin)


# ---------------------------------------------------------------------------
# 6. 编排：把各算法结果写入矩阵；再做验收级语义校验
# ---------------------------------------------------------------------------


def analyze(matrix: ConditionMatrix, config: Mapping[str, Any]) -> int:
    """运行全部真实算法并回填矩阵，返回完整区组大小。"""
    condition_ids = [c.condition_id for c in matrix.conditions]
    matrix.factor_space = design_space_coverage(matrix.factors, matrix.conditions)
    matrix.control_coverage = validate_control_coverage(matrix.conditions)
    matrix.comparabilities = pairwise_comparabilities(matrix.conditions)
    matrix.graph = build_condition_graph(matrix.conditions, matrix.comparabilities)
    comparable_count = sum(1 for p in matrix.comparabilities if p.comparable)
    matrix.pairwise_summary = {
        "pair_count": len(matrix.comparabilities),
        "comparable_count": comparable_count,
        "non_comparable_count": len(matrix.comparabilities) - comparable_count,
        "control_anchor_edges": sum(
            1 for e in matrix.graph.edges if e["kind"] == EDGE_CONTROL_ANCHOR),
        "single_factor_edges": sum(
            1 for e in matrix.graph.edges if e["kind"] == EDGE_SINGLE_FACTOR),
        "min_comparable_pairs": int(config["min_comparable_pairs"]),
    }
    upstream_available = (matrix.upstream_status.get("upstream_026") == "present")
    binding_report, _ = bind_confounder_notes(
        matrix.conditions, matrix.confounder_declarations, upstream_available,
        int(config["min_confounder_notes"]), int(config["min_reason_chars"]))
    matrix.binding_report = binding_report
    spec = {
        "total": matrix.total_sample_size,
        "seed": matrix.seed,
        "condition_ids": condition_ids,
        "weights": dict(matrix.weights),
        "strata": list(matrix.stratum_labels),
        "block_repeats": matrix.block_repeats,
        "stratum_sizes": dict(matrix.stratum_sizes),
    }
    matrix.allocation_spec = spec
    records, per_condition, sizes, block_size = deterministic_allocation(spec)
    matrix.allocation = records
    matrix.stratum_sizes = dict(sizes)
    for cond in matrix.conditions:
        cond.allocated = int(per_condition.get(cond.condition_id, 0))
    matrix.conservation = allocation_conservation(
        records, matrix.total_sample_size, condition_ids)
    matrix.allocation_fingerprint = allocation_fingerprint_of(records)
    matrix.balance = balance_metrics(
        records, condition_ids, matrix.weights, matrix.total_sample_size,
        float(config["balance_tolerance_ratio"]), block_size,
        matrix.stratum_sizes)
    return block_size


def validate_matrix(matrix: ConditionMatrix,
                    config: Mapping[str, Any]) -> list[dict[str, str]]:
    """把 028 验收标准逐条转成基于真实计算结果的 schema 问题清单。"""
    issues: list[dict[str, str]] = []
    if not matrix.control_coverage.get("ok"):
        issues.append({
            "path": "control_coverage",
            "message": "至少含阴性/基线对照的验收标准未满足",
            "level": "error",
        })
    if not matrix.control_coverage.get("all_five_types"):
        issues.append({
            "path": "condition_types",
            "message": "五种条件类型未全部出现（设计完整性提示）",
            "level": "warning",
        })
    ids = [c.condition_id for c in matrix.conditions]
    if len(ids) != len(set(ids)):
        issues.append({
            "path": "conditions", "message": "条件编号存在重复", "level": "error"})
    if any(c.ctype not in CONDITION_TYPES for c in matrix.conditions):
        issues.append({
            "path": "conditions", "message": "存在非法条件类型", "level": "error"})
    keys = [combination_key(c.factor_levels) for c in matrix.conditions]
    if len(keys) != len(set(keys)):
        issues.append({
            "path": "conditions", "message": "条件组合键存在重复", "level": "error"})
    if matrix.factor_space.get("duplicate_condition_keys", 0) > 0:
        issues.append({
            "path": "factor_space", "message": "因子组合去重发现重复采用",
            "level": "error"})
    upstream_available = (matrix.upstream_status.get("upstream_026") == "present")
    _, binding_issues = bind_confounder_notes(
        matrix.conditions, matrix.confounder_declarations, upstream_available,
        int(config["min_confounder_notes"]), int(config["min_reason_chars"]))
    issues.extend(binding_issues)
    comparable_count = matrix.pairwise_summary.get("comparable_count", 0)
    if comparable_count < int(config["min_comparable_pairs"]):
        issues.append({
            "path": "pairwise",
            "message": f"仅单一因子差异的可比条件对不足（{comparable_count}）",
            "level": "error",
        })
    if not matrix.conservation.get("ok"):
        issues.append({
            "path": "randomization", "message": "分配不守恒", "level": "error"})
    if not matrix.balance.within_tolerance:
        issues.append({
            "path": "balance", "message": "分配平衡性超出容差", "level": "error"})
    recomputed = recompute_allocation(matrix.allocation_spec)
    if recomputed != matrix.allocation_fingerprint:
        issues.append({
            "path": "randomization",
            "message": "固定种子复跑分配序列不一致", "level": "error"})
    if not upstream_available:
        issues.append({
            "path": "upstream_026",
            "message": "026 混杂变量上游缺失，已如实标记为本地声明绑定",
            "level": "info"})
    return issues


# ---------------------------------------------------------------------------
# 7. 产物渲染：主产物 JSON / 明细 JSON / CSV / JSONL / DOT / SVG / Markdown
# ---------------------------------------------------------------------------


def render_condition_dict(cond: Condition) -> dict[str, Any]:
    """主产物里单个条件的完整记录（含派生字段）。"""
    payload = cond.to_dict()
    payload["is_control_anchor"] = cond.is_control_anchor
    payload["combination_key"] = combination_key(cond.factor_levels)
    payload["confounder_note_count"] = len(cond.confounder_notes)
    payload["confounder_ids"] = [n.confounder_id for n in cond.confounder_notes]
    return payload


def render_main_payload(matrix: ConditionMatrix) -> dict[str, Any]:
    """主产物 028_conditions.json 的完整内容。"""
    condition_ids = [c.condition_id for c in matrix.conditions]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "project_title": matrix.project_title,
        "data_origin": matrix.data_origin,
        "notice": matrix.notice,
        "factors": [f.to_dict() for f in matrix.factors],
        "factor_space": dict(matrix.factor_space),
        "conditions": [render_condition_dict(c) for c in matrix.conditions],
        "control_coverage": dict(matrix.control_coverage),
        "confounder_declarations": [d.to_dict()
                                    for d in matrix.confounder_declarations],
        "confounder_binding": dict(matrix.binding_report),
        "pairwise_comparability": {
            **dict(matrix.pairwise_summary),
            "pairs": [p.to_dict() for p in matrix.comparabilities],
        },
        "randomization": {
            "method": "stratified_permuted_block",
            "seed": matrix.seed,
            "total_sample_size": matrix.total_sample_size,
            "condition_ids": condition_ids,
            "strata": list(matrix.stratum_labels),
            "stratum_sizes": dict(matrix.stratum_sizes),
            "weights": dict(matrix.weights),
            "block_repeats": matrix.block_repeats,
            "block_size": matrix.balance.block_size,
            "conservation": dict(matrix.conservation),
            "allocation_fingerprint": matrix.allocation_fingerprint,
            "record_count": len(matrix.allocation),
        },
        "allocation_balance": matrix.balance.to_dict(),
        "condition_graph": matrix.graph.to_dict(),
        "schema_issues": [dict(i) for i in matrix.schema_issues],
        "upstream_status": dict(matrix.upstream_status),
        "statement": "本文件把录入的条件设计结构化为可复算矩阵；"
                     "随机化序列是分配方案而非已入组事实，混杂说明是设计声明而非混杂已控制",
    }


def render_condition_detail(matrix: ConditionMatrix) -> dict[str, Any]:
    """每条件的明细：混杂说明全文、分配数、相关的可比/对照关系边。"""
    detail: list[dict[str, Any]] = []
    for cond in matrix.conditions:
        related_pairs = [
            p.to_dict() for p in matrix.comparabilities
            if cond.condition_id in (p.condition_a, p.condition_b)
        ]
        related_edges = [
            dict(e) for e in matrix.graph.edges
            if cond.condition_id in (e["from"], e["to"])
        ]
        detail.append({
            **render_condition_dict(cond),
            "confounder_notes": [n.to_dict() for n in cond.confounder_notes],
            "related_pairs": related_pairs,
            "related_edges": related_edges,
        })
    return {
        "count": len(detail),
        "binding_level": matrix.binding_report.get("binding_level", ""),
        "conditions": detail,
    }


def render_condition_rows(matrix: ConditionMatrix) -> list[dict[str, Any]]:
    """条件矩阵 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for cond in matrix.conditions:
        rows.append({
            "condition_id": cond.condition_id,
            "name": cond.name,
            "type": cond.ctype,
            "is_control_anchor": int(cond.is_control_anchor),
            "purpose": cond.purpose,
            "rationale": cond.rationale,
            "factor_levels": combination_key(cond.factor_levels),
            "combination_key": combination_key(cond.factor_levels),
            "confounder_note_count": len(cond.confounder_notes),
            "confounder_ids": ",".join(
                n.confounder_id for n in cond.confounder_notes),
            "allocated": cond.allocated,
        })
    return rows


def render_allocation_rows(matrix: ConditionMatrix) -> list[dict[str, Any]]:
    """逐单元分配记录 CSV / JSONL 行。"""
    return [r.to_dict() for r in matrix.allocation]


def render_pairwise_rows(matrix: ConditionMatrix) -> list[dict[str, Any]]:
    """成对可比性 CSV 行。"""
    return [{
        "condition_a": p.condition_a,
        "condition_b": p.condition_b,
        "differing_factors": "|".join(p.differing_factors),
        "differing_count": p.differing_count,
        "comparable": int(p.comparable),
        "relation": p.relation,
    } for p in matrix.comparabilities]


def render_graph_payload(matrix: ConditionMatrix) -> dict[str, Any]:
    """对照关系图的结构化 JSON：节点带类型，边带类型与差异因子。"""
    type_by_id = {c.condition_id: c.ctype for c in matrix.conditions}
    nodes = [{
        "condition_id": cid,
        "type": type_by_id.get(cid, ""),
        "is_control_anchor": cid in {
            c.condition_id for c in matrix.conditions
            if c.ctype in CONTROL_ANCHOR_TYPES},
    } for cid in matrix.graph.nodes]
    return {
        "node_count": len(nodes),
        "edge_count": matrix.graph.edge_count,
        "nodes": nodes,
        "edges": [dict(e) for e in matrix.graph.edges],
        "edge_kinds": sorted({e["kind"] for e in matrix.graph.edges}),
        "legend": dict(TYPE_COLORS),
    }


def render_graph_dot(matrix: ConditionMatrix) -> str:
    """把对照关系图渲染成合法 Graphviz DOT 文本。"""
    lines: list[str] = [
        "digraph condition_graph {",
        "  rankdir=LR;",
        '  node [shape=box, style="filled,rounded", fontname="Helvetica"];',
    ]
    for cond in matrix.conditions:
        color = TYPE_COLORS.get(cond.ctype, DEFAULT_NODE_COLOR)
        lines.append(
            f'  "{cond.condition_id}" '
            f'[label="{cond.condition_id} {cond.ctype}", '
            f'fillcolor="{color}", fontcolor="#ffffff"];'
        )
    for edge in matrix.graph.edges:
        label = f"{edge['kind']}:{edge['factor']}"
        lines.append(
            f'  "{edge["from"]}" -> "{edge["to"]}" [label="{label}"];'
        )
    lines.append("}")
    return "\n".join(lines) + "\n"


def render_graph_svg(matrix: ConditionMatrix) -> str:
    """把对照关系图渲染成合法 SVG（坐标由节点序号与类型真实映射）。"""
    type_by_id = {c.condition_id: c.ctype for c in matrix.conditions}
    node_count = len(matrix.graph.nodes)
    width = 820
    height = 70 + max(1, node_count) * 92
    centers: dict[str, tuple[int, int]] = {}
    y_cursor = 50
    for cid in matrix.graph.nodes:
        centers[cid] = (330, y_cursor + 18)
        y_cursor += 92
    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
    ]
    for edge in matrix.graph.edges:
        x1, y1 = centers.get(edge["from"], (330, 50))
        x2, y2 = centers.get(edge["to"], (330, 50))
        stroke = "#e67e22" if edge["kind"] == EDGE_CONTROL_ANCHOR else "#7f8c8d"
        parts.append(
            f'<line x1="{x1 + 112}" y1="{y1}" x2="{x2 - 112}" y2="{y2}" '
            f'stroke="{stroke}" stroke-width="2"/>'
        )
        label = xml_escape(f"{edge['kind']}:{edge['factor']}")
        mid_x = (x1 + x2) // 2
        mid_y = (y1 + y2) // 2
        parts.append(
            f'<text x="{mid_x}" y="{mid_y}" font-size="11" '
            f'fill="#34495e" text-anchor="middle">{label}</text>'
        )
    for cid in matrix.graph.nodes:
        cx, cy = centers[cid]
        color = TYPE_COLORS.get(type_by_id.get(cid, ""), DEFAULT_NODE_COLOR)
        parts.append(
            f'<rect x="{cx - 112}" y="{cy - 22}" width="224" height="44" '
            f'rx="6" fill="{color}"/>'
        )
        label = xml_escape(f"{cid} {type_by_id.get(cid, '')}")
        parts.append(
            f'<text x="{cx}" y="{cy + 4}" font-size="13" fill="#ffffff" '
            f'text-anchor="middle">{label}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_balance_payload(matrix: ConditionMatrix) -> dict[str, Any]:
    """平衡性与守恒的结构化记录。"""
    return {
        "formula": "chi_square = sum((observed - expected)^2 / expected); "
                   "expected = total * weight / sum(weights)",
        "balance": matrix.balance.to_dict(),
        "conservation": dict(matrix.conservation),
        "stratum_sizes": dict(matrix.stratum_sizes),
        "allocation_fingerprint": matrix.allocation_fingerprint,
    }


def render_metrics_payload(matrix: ConditionMatrix) -> dict[str, Any]:
    """运行指标汇总（供人工复核，不含任何研究判定文字）。"""
    return {
        "condition_count": len(matrix.conditions),
        "factor_count": len(matrix.factors),
        "total_combinations": matrix.factor_space.get("total_combinations", 0),
        "adopted_conditions": matrix.factor_space.get("adopted_conditions", 0),
        "design_coverage": matrix.factor_space.get("coverage", 0.0),
        "control_count": matrix.control_coverage.get("control_count", 0),
        "all_five_types": matrix.control_coverage.get("all_five_types", False),
        "pair_count": matrix.pairwise_summary.get("pair_count", 0),
        "comparable_count": matrix.pairwise_summary.get("comparable_count", 0),
        "total_sample_size": matrix.total_sample_size,
        "seed": matrix.seed,
        "stratum_count": len(matrix.stratum_labels),
        "conservation_ok": matrix.conservation.get("ok", False),
        "observed_sum": matrix.conservation.get("observed_sum", 0),
        "chi_square": matrix.balance.chi_square,
        "max_abs_deviation": matrix.balance.max_abs_deviation,
        "within_tolerance": matrix.balance.within_tolerance,
        "graph_node_count": len(matrix.graph.nodes),
        "graph_edge_count": matrix.graph.edge_count,
        "confounder_binding_level": matrix.binding_report.get("binding_level", ""),
        "upstream_026_status": matrix.upstream_status.get("upstream_026", "absent"),
        "upstream_027_status": matrix.upstream_status.get("upstream_027", "absent"),
        "data_origin": matrix.data_origin,
    }


def render_verification_payload(matrix: ConditionMatrix,
                                issues: Sequence[Mapping[str, str]]) -> dict[str, Any]:
    """校验记录：问题清单、绑定层级、上游状态、方法学参数。"""
    error_count = sum(1 for i in issues if i.get("level") == "error")
    warning_count = sum(1 for i in issues if i.get("level") == "warning")
    info_count = sum(1 for i in issues if i.get("level") == "info")
    return {
        "issues": [dict(i) for i in issues],
        "error_count": error_count,
        "warning_count": warning_count,
        "info_count": info_count,
        "binding_level": matrix.binding_report.get("binding_level", ""),
        "upstream_status": dict(matrix.upstream_status),
        "confounder_declarations": [d.to_dict()
                                    for d in matrix.confounder_declarations],
        "method_parameters": {
            "block_repeats": matrix.block_repeats,
            "min_confounder_notes": int(
                matrix.config.get("min_confounder_notes", DEFAULT_MIN_CONFOUNDER_NOTES)),
            "min_reason_chars": int(
                matrix.config.get("min_reason_chars", DEFAULT_MIN_REASON_CHARS)),
            "balance_tolerance_ratio": float(
                matrix.config.get("balance_tolerance_ratio",
                                  DEFAULT_BALANCE_TOLERANCE_RATIO)),
        },
        "statement": "标识符/格式合规不等于混杂已真实控制；上游缺失按输入框声明绑定并如实标注",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测的落盘记录。"""
    passed = sum(1 for c in cases if c.get("passed"))
    return {
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "all_passed": passed == len(cases) and len(cases) > 0,
        "cases": [dict(c) for c in cases],
    }


def render_markdown(matrix: ConditionMatrix, checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """把条件矩阵渲染成人类可读的 Markdown 报告（不补写研究内容）。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# {spec.number} {spec.slug} · 实验条件矩阵与对照关系",
        "",
        "> 本文件由结构化输入经确定性算法生成；条件、因子、混杂说明与样本量"
        "均来自输入材料。数据来源：" + matrix.data_origin + "。",
        "",
        "## 1. 步骤规格（来源：steps_data.py / SKILL.md）",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["步骤", f"{spec.number}/100"],
             ["职责", spec.duty],
             ["输入", spec.inputs],
             ["输出", spec.outputs],
             ["产物路径", spec.artifact],
             ["验收标准", spec.acceptance],
             ["数据来源", matrix.data_origin],
             ["合成声明", matrix.notice or "无"]],
        ),
        "",
        "## 2. 数据血缘与上游绑定",
        "",
        io.markdown_table(
            ["项目", "状态/值"],
            [["026 混杂变量上游", matrix.upstream_status.get("upstream_026", "absent")],
             ["027 指标上游", matrix.upstream_status.get("upstream_027", "absent")],
             ["混杂变量来源", matrix.upstream_status.get("confounder_source", "")],
             ["绑定层级", matrix.binding_report.get("binding_level", "")],
             ["声明混杂变量数", matrix.binding_report.get(
                 "declared_confounder_count", 0)],
             ["未绑定说明数", matrix.binding_report.get("unresolved_count", 0)]],
        ),
        "",
        "## 3. 因子空间与全组合枚举",
        "",
        io.markdown_table(
            ["因子", "水平数", "水平", "角色"],
            [[f.name, f.level_count, ",".join(f.levels), f.role]
             for f in matrix.factors],
        ),
        "",
        f"- 全组合枚举原始数：{matrix.factor_space.get('enumerated_raw', 0)}",
        f"- 去重后设计空间组合数：{matrix.factor_space.get('total_combinations', 0)}",
        f"- 去重移除：{matrix.factor_space.get('duplicate_removed', 0)}",
        f"- 实际采用条件数：{matrix.factor_space.get('adopted_conditions', 0)}",
        f"- 落入设计空间的采用组合：{matrix.factor_space.get('adopted_in_space', 0)}",
        f"- 设计空间覆盖率：{matrix.factor_space.get('coverage', 0.0):.4f}",
        "",
        "## 4. 条件矩阵（每组目的 + 理由）",
        "",
        io.markdown_table(
            ["编号", "名称", "类型", "对照锚点", "因子水平组合", "目的", "理由",
             "混杂说明数", "分配数"],
            [[c.condition_id, c.name, c.ctype,
              int(c.is_control_anchor), combination_key(c.factor_levels),
              c.purpose, c.rationale, len(c.confounder_notes), c.allocated]
             for c in matrix.conditions],
        ),
        "",
        "## 5. 对照组齐全性与混杂排除说明",
        "",
        io.markdown_table(
            ["项目", "值"],
            [["对照条件数", matrix.control_coverage.get("control_count", 0)],
             ["阴性对照", matrix.control_coverage.get("has_negative_control", False)],
             ["基线对照", matrix.control_coverage.get("has_baseline", False)],
             ["满足阴性/基线对照", matrix.control_coverage.get(
                 "has_negative_or_baseline", False)],
             ["阳性对照", matrix.control_coverage.get("has_positive_control", False)],
             ["五类齐全", matrix.control_coverage.get("all_five_types", False)],
             ["出现的类型", ",".join(matrix.control_coverage.get(
                 "types_present", []))]],
        ),
        "",
        "每个条件的混杂排除说明（绑定到声明的混杂变量）：",
        "",
        io.markdown_table(
            ["条件", "混杂变量 ID", "排除理由", "控制动作", "绑定层级"],
            [[c.condition_id, n.confounder_id, n.reason, n.control_action,
              matrix.binding_report.get("binding_level", "")]
             for c in matrix.conditions for n in c.confounder_notes],
        ),
        "",
        "## 6. 成对可比性（仅单一因子差异）",
        "",
        io.markdown_table(
            ["条件 A", "条件 B", "差异因子", "差异数", "可比", "关系"],
            [[p.condition_a, p.condition_b,
              "|".join(p.differing_factors) or "无", p.differing_count,
              int(p.comparable), p.relation]
             for p in matrix.comparabilities],
        ),
        "",
        "## 7. 条件编号与对照关系图",
        "",
        "关系图同时以结构化 JSON（`028_condition_graph.json`）、Graphviz DOT"
        "（`028_condition_graph.dot`）与 SVG（`028_condition_graph.svg`）落盘。"
        "下图为 DOT 文本：",
        "",
        "```dot",
        render_graph_dot(matrix).rstrip("\n"),
        "```",
        "",
        "## 8. 确定性分层区组随机化分配",
        "",
        io.markdown_table(
            ["项目", "值"],
            [["方法", "分层 + 置换区组（stratified_permuted_block）"],
             ["固定种子", matrix.seed],
             ["总样本数", matrix.total_sample_size],
             ["分层数", len(matrix.stratum_labels)],
             ["分层标签", ",".join(matrix.stratum_labels)],
             ["完整区组大小", matrix.balance.block_size],
             ["区组重复", matrix.block_repeats],
             ["守恒通过", matrix.conservation.get("ok", False)],
             ["分配记录数", matrix.conservation.get("records_count", 0)],
             ["各条件分配和", matrix.conservation.get("observed_sum", 0)],
             ["序列指纹", matrix.allocation_fingerprint]],
        ),
        "",
        "逐单元分配记录（前 12 条，全量见 028_allocation.csv / .jsonl）：",
        "",
        io.markdown_table(
            ["单元", "分层", "区组序号", "层内序号", "条件"],
            [[r.unit_id, r.stratum, r.block_index, r.draw_index, r.condition_id]
             for r in matrix.allocation[:12]],
        ),
        "",
        "## 9. 分配平衡性复算",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["总单元数", matrix.balance.total_units],
             ["各条件实际分配", io.dumps_json(
                 matrix.balance.per_condition, pretty=False)],
             ["各条件期望分配", io.dumps_json(
                 matrix.balance.expected_per_condition, pretty=False)],
             ["最大绝对偏差", round(matrix.balance.max_abs_deviation, 6)],
             ["允许偏差", round(matrix.balance.allowed_deviation, 6)],
             ["卡方统计量", round(matrix.balance.chi_square, 6)],
             ["变异系数", round(matrix.balance.coefficient_of_variation, 6)],
             ["分层内最大偏差", round(
                 matrix.balance.max_stratum_deviation, 6)],
             ["容差比例", matrix.balance.tolerance_ratio],
             ["平衡达标", matrix.balance.within_tolerance]],
        ),
        "",
        "## 10. 验收断言逐条结果",
        "",
    ]
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据", "证据文件"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ))
    else:
        lines.append("本次执行未产生验收断言（通常为输入缺失导致阻塞）。")
    lines.extend([
        "",
        "## 11. 口径说明",
        "",
        "- 条件、因子、混杂说明、样本量、分层与权重均来自输入材料，程序只做"
        "结构化、枚举、判定、随机化与复算，不代写研究判定。",
        "- 随机化序列是分配方案，不是受试者已入组的事实；是否执行、何时执行"
        "由研究者决定（requires_human=True）。",
        "- 混杂排除说明是设计声明，绑定到 026 混杂变量；上游缺失时按输入声明"
        "绑定并如实标注，格式合规不等于混杂已真实控制。",
        "- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，其产物"
        "不是科研证据，仅用于验证代码路径真实可执行。",
        "- 平衡性卡方统计量与偏差均为纯 Python 复算值；容差阈值可通过"
        " config.json 的 condition_balance_tolerance 覆盖。",
        "",
    ])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 8. 内嵌确定性自测（不依赖任何外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；带容差的数值比较用于浮点公式结果。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """验证某调用确实抛出指定领域异常。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """≥40 条确定性用例，覆盖规格、工具、算法、随机化、渲染与往返。"""

    def _note(cid: str, reason: str, action: str) -> dict[str, str]:
        return {"confounder_id": cid, "reason": reason, "control_action": action}

    def _probe_payload() -> dict[str, Any]:
        return {
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "project_title": "condition design self-test probe",
            "factors": [
                {"name": "prompt_style", "levels": ["plain", "structured"],
                 "role": "independent"},
                {"name": "retrieval", "levels": ["off", "on"],
                 "role": "independent"},
                {"name": "verification", "levels": ["none", "self_check"],
                 "role": "independent"},
            ],
            "confounders": [
                {"id": "CF01", "name": "model_version",
                 "control_strategy": "固定同一模型权重"},
                {"id": "CF02", "name": "input_length",
                 "control_strategy": "统一 token 截断上限"},
                {"id": "CF03", "name": "evaluator",
                 "control_strategy": "同一评分器与盲法"},
                {"id": "CF04", "name": "time_budget",
                 "control_strategy": "统一推理时延预算"},
            ],
            "conditions": [
                {"id": "C01", "name": "no_signal_negative",
                 "type": "negative_control",
                 "factor_levels": {"prompt_style": "plain", "retrieval": "off",
                                   "verification": "none"},
                 "purpose": "提供无任何处理信号的阴性参照，界定测量下限",
                 "rationale": "该组合不启用待测机制，用作判断背景响应幅度的参照",
                 "confounder_notes": [
                     _note("CF01", "固定同一模型权重，使模型版本不随条件变化",
                           "权重哈希锁定"),
                     _note("CF02", "统一输入截断长度，消除长度差异带来的偏移",
                           "统一截断策略"),
                 ]},
                {"id": "C02", "name": "plain_prompt_baseline", "type": "baseline",
                 "factor_levels": {"prompt_style": "structured", "retrieval": "off",
                                   "verification": "none"},
                 "purpose": "作为结构化提示但无检索无校验的基线对照",
                 "rationale": "仅相对阴性对照改变提示样式，用于隔离提示因子贡献",
                 "confounder_notes": [
                     _note("CF01", "与阴性对照共用同一模型权重，锁定版本混杂",
                           "权重哈希锁定"),
                     _note("CF03", "评分器保持同一实例并采用盲法，消除评分口径漂移",
                           "评分器实例固定"),
                 ]},
                {"id": "C03", "name": "retrieval_treatment", "type": "treatment",
                 "factor_levels": {"prompt_style": "structured", "retrieval": "on",
                                   "verification": "none"},
                 "purpose": "启用检索的处理条件，检验检索因子的净效应",
                 "rationale": "仅相对基线打开检索，保持提示与校验不变以单一因子比较",
                 "confounder_notes": [
                     _note("CF02", "输入长度统一截断，避免检索引入长度混杂",
                           "统一截断策略"),
                     _note("CF04", "推理时延预算统一，排除计算时间差异",
                           "时延预算固定"),
                 ]},
                {"id": "C04", "name": "verification_ablation", "type": "ablation",
                 "factor_levels": {"prompt_style": "structured", "retrieval": "on",
                                   "verification": "self_check"},
                 "purpose": "在处理链上追加自校验环节，观察消融式增量",
                 "rationale": "仅相对处理条件改变校验因子，形成单一因子差异",
                 "confounder_notes": [
                     _note("CF01", "模型权重与处理条件一致，锁定版本混杂",
                           "权重哈希锁定"),
                     _note("CF03", "评分器与盲法口径保持一致，避免评分漂移",
                           "评分器实例固定"),
                 ]},
                {"id": "C05", "name": "human_reference_positive",
                 "type": "positive_control",
                 "factor_levels": {"prompt_style": "plain", "retrieval": "on",
                                   "verification": "self_check"},
                 "purpose": "作为人工参考式的阳性对照，检验体系能否识别已知强信号",
                 "rationale": "与消融条件仅差提示因子，便于核验判定链路的有效性",
                 "confounder_notes": [
                     _note("CF04", "时延预算与其余条件一致，排除时间预算混杂",
                           "时延预算固定"),
                     _note("CF02", "统一截断长度，避免参考样本长度差异",
                           "统一截断策略"),
                 ]},
            ],
            "randomization": {
                "total_sample_size": 123,
                "seed": 20261115,
                "strata": {"batch": ["B1", "B2", "B3"]},
                "weights": {"C01": 1, "C02": 1, "C03": 1, "C04": 1, "C05": 1},
                "block_repeats": 2,
            },
        }

    cases: list[dict[str, Any]] = []
    cfg = {
        "block_repeats": DEFAULT_BLOCK_REPEATS,
        "min_confounder_notes": DEFAULT_MIN_CONFOUNDER_NOTES,
        "min_reason_chars": DEFAULT_MIN_REASON_CHARS,
        "balance_tolerance_ratio": DEFAULT_BALANCE_TOLERANCE_RATIO,
        "min_comparable_pairs": DEFAULT_MIN_COMPARABLE_PAIRS,
        "framework_seed": DEFAULT_RANDOMIZATION_SEED,
    }
    status = {"upstream_026": "absent", "upstream_027": "absent",
              "confounder_source": "", "detail": ""}
    probe = _probe_payload()
    matrix = build_matrix_from_payload(
        probe, cfg, status, None, DATA_ORIGIN_SYNTHETIC)
    block_size = analyze(matrix, cfg)
    issues = validate_matrix(matrix, cfg)
    matrix.schema_issues = list(issues)
    ids = [c.condition_id for c in matrix.conditions]

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug,
                       "condition_design"))
    cases.append(_case("spec_artifact_matches", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("spec_acceptance_mentions_control",
                       "阴性" in spec_of(STEP_NUM).acceptance, True))
    cases.append(_case("spec_acceptance_mentions_confounder",
                       "混杂" in spec_of(STEP_NUM).acceptance, True))
    cases.append(_case("condition_types_count", len(CONDITION_TYPES), 5))
    cases.append(_case("control_anchor_types",
                       CONTROL_ANCHOR_TYPES, {"negative_control", "baseline"}))

    # --- 文本 / 标识 / 确定性工具 ---
    cases.append(_case("stable_hash_deterministic",
                       stable_hash("abc"), stable_hash("abc")))
    cases.append(_case("stable_hash_distinct",
                       stable_hash("abc") != stable_hash("abd"), True))
    cases.append(_case("derive_seed_deterministic",
                       derive_seed(7, "batch", "B1"),
                       derive_seed(7, "batch", "B1")))
    cases.append(_case("derive_seed_distinct",
                       derive_seed(7, "batch", "B1") !=
                       derive_seed(7, "batch", "B2"), True))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace(" a  b\n c "), "a b c"))
    cases.append(_case("fold_unicode",
                       fold_unicode("caf\u00e9"), "cafe"))
    cases.append(_case("xml_escape_all",
                       xml_escape("a&b<c>d\"e'f"),
                       "a&amp;b&lt;c&gt;d&quot;e&apos;f"))
    cases.append(_case("validate_condition_id_good",
                       validate_condition_id("C01"), True))
    cases.append(_case("validate_condition_id_bad",
                       validate_condition_id("X1"), False))
    cases.append(_case("validate_factor_name_good",
                       validate_factor_name("prompt_style"), True))
    cases.append(_case("validate_factor_name_bad",
                       validate_factor_name("1bad"), False))
    cases.append(_case("validate_level_value_good",
                       validate_level_value("self_check"), True))
    cases.append(_case("validate_level_value_bad",
                       validate_level_value("has space"), False))
    cases.append(_case("slugify", slugify("Hello, World! 2026"),
                       "hello-world-2026"))

    # --- 全组合枚举 / 去重 / 差异判定（含已知参考值） ---
    cases.append(_case("combination_key_sorted",
                       combination_key({"b": "2", "a": "1"}), "a=1|b=2"))
    cases.append(_case("enumerate_combinations_8",
                       len(enumerate_factor_combinations(matrix.factors)), 8))
    cases.append(_case("enumerate_first_combo",
                       enumerate_factor_combinations(matrix.factors)[0],
                       {"prompt_style": "plain", "retrieval": "off",
                        "verification": "none"}))
    dup_unique, dup_removed = dedupe_combinations(
        [{"a": "x"}, {"a": "x"}, {"a": "y"}])
    cases.append(_case("dedupe_unique_count", len(dup_unique), 2))
    cases.append(_case("dedupe_removed_count", len(dup_removed), 1))
    cases.append(_case("differing_single",
                       differing_factors({"a": "1", "b": "2"},
                                         {"a": "1", "b": "3"}), ["b"]))
    cases.append(_case("differing_multi",
                       differing_factors({"a": "1", "b": "2"},
                                         {"a": "9", "b": "3"}), ["a", "b"]))
    cases.append(_case("hamming_one",
                       hamming_factor_distance({"a": "1", "b": "2"},
                                               {"a": "1", "b": "3"}), 1))
    cases.append(_case("hamming_two",
                       hamming_factor_distance({"a": "1", "b": "2"},
                                               {"a": "9", "b": "3"}), 2))

    # --- 配额 / 卡方 / 区组（含已知参考值） ---
    cases.append(_case("allocate_quotas_known",
                       allocate_quotas(10, {"a": 1, "b": 1, "c": 1},
                                       ["a", "b", "c"]),
                       {"a": 4, "b": 3, "c": 3}))
    cases.append(_case("allocate_quotas_conservation",
                       sum(allocate_quotas(10, {"a": 1, "b": 1, "c": 1},
                                          ["a", "b", "c"]).values()), 10))
    cases.append(_case("allocate_quotas_123_uniform",
                       allocate_quotas(123, {"B1": 1, "B2": 1, "B3": 1},
                                       ["B1", "B2", "B3"]),
                       {"B1": 41, "B2": 41, "B3": 41}))
    cases.append(_case("chi_square_known",
                       chi_square_goodness_of_fit([8, 12, 10], [10, 10, 10]),
                       0.8, tolerance=1e-9))
    cases.append(_case("chi_square_zero",
                       chi_square_goodness_of_fit([10, 10, 10], [10, 10, 10]),
                       0.0, tolerance=1e-9))
    block_rng = random.Random(7)
    block_labels = permuted_block_labels(
        ids, {cid: 1 for cid in ids}, 41, 2, block_rng)
    cases.append(_case("permuted_block_length", len(block_labels), 41))
    cases.append(_case("permuted_block_conservation",
                       sum(Counter(block_labels).values()), 41))

    # --- 对照齐全 / 混杂绑定 / 可比性 / 关系图 ---
    cases.append(_case("control_coverage_ok",
                       validate_control_coverage(matrix.conditions)["ok"], True))
    cases.append(_case("control_coverage_all_five",
                       validate_control_coverage(
                           matrix.conditions)["all_five_types"], True))
    cases.append(_case("control_coverage_fail",
                       validate_control_coverage(
                           [Condition("CX", "x", "treatment", {})])["ok"], False))
    binding_report, binding_issues = bind_confounder_notes(
        matrix.conditions, matrix.confounder_declarations, False, 1, 6)
    cases.append(_case("bind_all_bound", binding_report["all_bound"], True))
    cases.append(_case("bind_no_issues", len(binding_issues), 0))
    empty_note_cond = Condition("CX", "x", "treatment",
                                dict(matrix.conditions[0].factor_levels))
    _, missing_issues = bind_confounder_notes(
        [empty_note_cond], matrix.confounder_declarations, False, 1, 6)
    cases.append(_case("bind_missing_notes_detected",
                       len(missing_issues) > 0, True))
    unknown_note_cond = Condition(
        "CX", "x", "treatment", dict(matrix.conditions[0].factor_levels),
        confounder_notes=[ConfounderNote("CF99", "理由文字足够长", "")])
    unknown_report, _ = bind_confounder_notes(
        [unknown_note_cond], matrix.confounder_declarations, False, 1, 6)
    cases.append(_case("bind_unbound_detected",
                       unknown_report["unresolved_count"] > 0, True))
    comps = pairwise_comparabilities(matrix.conditions)
    cases.append(_case("pairwise_pair_count", len(comps), 10))
    comparable_comps = [p for p in comps if p.comparable]
    cases.append(_case("pairwise_comparable_count", len(comparable_comps), 4))
    cases.append(_case("pairwise_comparable_single_factor",
                       all(p.differing_count == 1 for p in comparable_comps),
                       True))
    cases.append(_case("graph_nodes_count", len(matrix.graph.nodes), 5))
    cases.append(_case("graph_edges_count", matrix.graph.edge_count, 4))
    cases.append(_case("graph_has_control_anchor",
                       any(e["kind"] == EDGE_CONTROL_ANCHOR
                           for e in matrix.graph.edges), True))

    # --- 确定性随机化 / 守恒 / 平衡 / 复现 ---
    cases.append(_case("allocation_records_count", len(matrix.allocation), 123))
    cases.append(_case("conservation_ok", matrix.conservation["ok"], True))
    cases.append(_case("conservation_sum",
                       matrix.conservation["observed_sum"], 123))
    cases.append(_case("per_condition_sum",
                       sum(matrix.balance.per_condition.values()), 123))
    cases.append(_case("fingerprint_repeat_equal",
                       recompute_allocation(matrix.allocation_spec),
                       matrix.allocation_fingerprint))
    rec_a, _, _, _ = deterministic_allocation(matrix.allocation_spec)
    rec_b, _, _, _ = deterministic_allocation(matrix.allocation_spec)
    seq_a = [(r.unit_id, r.condition_id) for r in rec_a]
    seq_b = [(r.unit_id, r.condition_id) for r in rec_b]
    cases.append(_case("allocation_sequence_repeat_equal", seq_a == seq_b, True))
    spec_other_seed = dict(matrix.allocation_spec)
    spec_other_seed["seed"] = matrix.seed + 1
    rec_c, _, _, _ = deterministic_allocation(spec_other_seed)
    seq_c = [(r.unit_id, r.condition_id) for r in rec_c]
    cases.append(_case("allocation_different_seed_differs", seq_a != seq_c, True))
    cases.append(_case("balance_chi_square_nonneg",
                       matrix.balance.chi_square >= 0.0, True))
    cases.append(_case("balance_within_tolerance",
                       matrix.balance.within_tolerance, True))
    cases.append(_case("balance_block_size_known", block_size, 10))
    cases.append(_case("stratum_sizes_uniform",
                       sorted(matrix.stratum_sizes.values()), [41, 41, 41]))

    # --- 异常路径 ---
    cases.append(_case("enumerate_empty_raises",
                       _expect_raises(lambda: enumerate_factor_combinations([]),
                                      FactorSpaceError), True))
    cases.append(_case("quota_negative_raises",
                       _expect_raises(lambda: allocate_quotas(-1, {"a": 1}, ["a"]),
                                      AllocationError), True))
    cases.append(_case("bad_top_payload_raises",
                       _expect_raises(
                           lambda: build_matrix_from_payload([], cfg, status),
                           ConditionSchemaError), True))
    duplicate_input = _probe_payload()
    duplicate_input["conditions"].append(dict(duplicate_input["conditions"][0]))
    cases.append(_case("duplicate_condition_id_raises",
                       _expect_raises(
                           lambda: build_matrix_from_payload(
                               duplicate_input, cfg, status),
                           ConditionSchemaError), True))

    # --- 渲染结构 ---
    main_payload = render_main_payload(matrix)
    cases.append(_case("main_payload_condition_count",
                       len(main_payload["conditions"]), 5))
    cases.append(_case("main_payload_control_present",
                       main_payload["control_coverage"][
                           "has_negative_or_baseline"], True))
    cases.append(_case("condition_rows_count",
                       len(render_condition_rows(matrix)), 5))
    cases.append(_case("allocation_rows_count",
                       len(render_allocation_rows(matrix)), 123))
    cases.append(_case("pairwise_rows_count",
                       len(render_pairwise_rows(matrix)), 10))
    dot_text = render_graph_dot(matrix)
    cases.append(_case("graph_dot_structure",
                       "digraph" in dot_text
                       and dot_text.count(" -> ") == matrix.graph.edge_count,
                       True))
    svg_text = render_graph_svg(matrix)
    cases.append(_case("graph_svg_header", svg_text.startswith("<?xml"), True))
    cases.append(_case("graph_svg_svg_tag", "<svg" in svg_text, True))
    cases.append(_case("graph_svg_close",
                       svg_text.rstrip().endswith("</svg>"), True))
    cases.append(_case("graph_svg_rect_count",
                       svg_text.count("<rect"), len(matrix.graph.nodes)))
    cases.append(_case("graph_svg_line_count",
                       svg_text.count("<line"), matrix.graph.edge_count))
    report_text = render_markdown(
        matrix, list(Step028._preview_checks(matrix)), cfg)
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:6] in report_text, True))
    cases.append(_case("markdown_has_all_conditions",
                       all(cid in report_text for cid in ids), True))
    cases.append(_case("validation_no_error_issues",
                       sum(1 for i in issues if i["level"] == "error"), 0))

    # --- dataclass 往返一致 ---
    cases.append(_case("roundtrip_factor",
                       Factor.from_dict(matrix.factors[0].to_dict()).to_dict(),
                       matrix.factors[0].to_dict()))
    cases.append(_case("roundtrip_confounder_note",
                       ConfounderNote.from_dict(
                           matrix.conditions[0].confounder_notes[0].to_dict()
                       ).to_dict(),
                       matrix.conditions[0].confounder_notes[0].to_dict()))
    cases.append(_case("roundtrip_confounder_declaration",
                       ConfounderDeclaration.from_dict(
                           matrix.confounder_declarations[0].to_dict()
                       ).to_dict(),
                       matrix.confounder_declarations[0].to_dict()))
    cases.append(_case("roundtrip_condition",
                       Condition.from_dict(
                           matrix.conditions[0].to_dict()).to_dict(),
                       matrix.conditions[0].to_dict()))
    cases.append(_case("roundtrip_pairwise",
                       PairwiseComparability.from_dict(
                           matrix.comparabilities[0].to_dict()).to_dict(),
                       matrix.comparabilities[0].to_dict()))
    cases.append(_case("roundtrip_allocation_record",
                       AllocationRecord.from_dict(
                           matrix.allocation[0].to_dict()).to_dict(),
                       matrix.allocation[0].to_dict()))
    cases.append(_case("roundtrip_balance_metrics",
                       BalanceMetrics.from_dict(
                           matrix.balance.to_dict()).to_dict(),
                       matrix.balance.to_dict()))
    cases.append(_case("roundtrip_condition_graph",
                       ConditionGraph.from_dict(
                           matrix.graph.to_dict()).to_dict(),
                       matrix.graph.to_dict()))
    cases.append(_case("roundtrip_condition_matrix",
                       ConditionMatrix.from_dict(matrix.to_dict()).to_dict(),
                       matrix.to_dict()))
    return cases


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step028(Step):
    """028 condition_design：条件矩阵、对照齐全、混杂绑定、确定性随机化与验收。"""

    SPEC_NUM = 28  # 与 steps_data.py 的 num=28 对应（审计按字面量校验）
    requires_human = True
    description = ("把录入的实验条件结构化为带全组合枚举、单因子可比性、对照关系图、"
                   "确定性分层区组随机化与平衡性复算的条件矩阵，并逐条验收")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.matrix: ConditionMatrix | None = None
        self.issues: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.block_size = 0

    def _load(self) -> None:
        self.matrix = load_condition_spec(self.ctx, self.config)

    def _analyze(self) -> None:
        assert self.matrix is not None
        self.block_size = analyze(self.matrix, self.config)
        self.issues = validate_matrix(self.matrix, self.config)
        self.matrix.schema_issues = list(self.issues)
        blocking = [i for i in self.issues if i["level"] == "error"]
        if blocking:
            raise ConditionSchemaError(
                "输入材料不满足 028 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(i["message"]) for i in blocking[:12]))

    def _write(self) -> list[Any]:
        assert self.matrix is not None
        store = self.store
        matrix = self.matrix
        self.selftest_results = self_test()
        written: list[Any] = []
        written.append(store.write_json(
            ARTIFACT_MAIN, render_main_payload(matrix)))
        written.append(store.write_json(
            ARTIFACT_DETAIL_JSON, render_condition_detail(matrix)))
        written.append(store.write_csv(
            ARTIFACT_CONDITIONS_CSV, render_condition_rows(matrix),
            fieldnames=list(CONDITION_CSV_FIELDS)))
        allocation_rows = render_allocation_rows(matrix)
        written.append(store.write_csv(
            ARTIFACT_ALLOCATION_CSV, allocation_rows,
            fieldnames=list(ALLOCATION_CSV_FIELDS)))
        written.append(store.write_jsonl(
            ARTIFACT_ALLOCATION_JSONL, allocation_rows))
        written.append(store.write_csv(
            ARTIFACT_PAIRWISE_CSV, render_pairwise_rows(matrix),
            fieldnames=list(PAIRWISE_CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_GRAPH_JSON, render_graph_payload(matrix)))
        written.append(store.write_text(
            ARTIFACT_GRAPH_DOT, render_graph_dot(matrix)))
        written.append(store.write_text(
            ARTIFACT_GRAPH_SVG, render_graph_svg(matrix)))
        written.append(store.write_json(
            ARTIFACT_BALANCE_JSON, render_balance_payload(matrix)))
        written.append(store.write_json(
            ARTIFACT_METRICS_JSON, render_metrics_payload(matrix)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(matrix, self.issues)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        checks = self._checks()
        report = render_markdown(matrix, checks, self.config)
        written.append(store.write_text(ARTIFACT_REPORT_MD, report))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_checked=[UPSTREAM_CONFOUNDER_STEP,
                                         UPSTREAM_METRIC_STEP])
        self._load()
        self._analyze()
        written = self._write()
        assert self.matrix is not None
        metrics = render_metrics_payload(self.matrix)
        metrics["self_test_passed"] = sum(
            1 for c in self.selftest_results if c["passed"])
        metrics["self_test_total"] = len(self.selftest_results)
        metrics["schema_error_count"] = sum(
            1 for i in self.issues if i["level"] == "error")
        metrics["block_size"] = self.block_size
        return self.ctx.result(
            artifacts=written,
            metrics=metrics,
            note="条件、因子、混杂说明、样本量、分层与权重均来自输入材料；"
                 "程序只做结构化、全组合枚举、单因子可比性判定、确定性区组随机化"
                 "与守恒/平衡复算，不代写研究判定，随机化方案不等于已入组",
        )

    @staticmethod
    def _preview_checks(matrix: ConditionMatrix) -> list[Check]:
        """供自测渲染报告用的一组轻量真实断言（非恒真）。"""
        return [
            Check("preview_condition_count", len(matrix.conditions) >= 2,
                  f"条件数 {len(matrix.conditions)}"),
            Check("preview_control_present",
                  bool(matrix.control_coverage.get("has_negative_or_baseline")),
                  "对照齐全校验"),
        ]

    def _checks(self) -> list[Check]:
        """≥10 条基于产物内容 / 真实计算结果的验收断言。"""
        matrix = self.matrix
        checks: list[Check] = []
        if matrix is None:
            return [Check("matrix_loaded", False, "条件矩阵未装载")]
        main_exists = self.store.exists(ARTIFACT_MAIN)
        payload = self.store.read_json(ARTIFACT_MAIN) if main_exists else {}
        conditions = payload.get("conditions", [])
        cc = payload.get("control_coverage", {})
        checks.append(Check(
            "main_artifact_name_matches_spec",
            ARTIFACT_MAIN == self.spec.artifact_rel,
            f"主产物 {ARTIFACT_MAIN} / 规格 {self.spec.artifact_rel}",
            ARTIFACT_MAIN))
        checks.append(Check(
            "main_payload_condition_count_matches",
            bool(conditions) and len(conditions) == len(matrix.conditions),
            f"主产物条件数 {len(conditions)} / 矩阵 {len(matrix.conditions)}",
            ARTIFACT_MAIN))
        checks.append(Check(
            "negative_or_baseline_control_present",
            bool(cc.get("has_negative_or_baseline"))
            and cc.get("control_count", 0) >= 1,
            f"对照条件数 {cc.get('control_count', 0)}，"
            f"阴性/基线齐全 {cc.get('has_negative_or_baseline', False)}",
            ARTIFACT_MAIN))
        checks.append(Check(
            "all_condition_types_valid",
            bool(conditions) and all(
                c.get("type") in CONDITION_TYPES for c in conditions),
            "全部条件类型落在五种枚举内", ARTIFACT_MAIN))
        checks.append(Check(
            "all_five_condition_types_present",
            bool(cc.get("all_five_types")),
            f"出现的类型 {cc.get('types_present', [])}", ARTIFACT_MAIN))
        checks.append(Check(
            "every_condition_has_confounder_notes",
            bool(conditions) and all(
                c.get("confounder_note_count", 0) >= 1 for c in conditions),
            "每个条件至少一条混杂排除说明", ARTIFACT_DETAIL_JSON))
        cb = payload.get("confounder_binding", {})
        checks.append(Check(
            "confounder_notes_all_bound",
            bool(cb.get("all_bound")) and cb.get("unresolved_count", 0) == 0,
            f"未绑定说明 {cb.get('unresolved_count', 0)} 条，"
            f"绑定层级 {cb.get('binding_level', '')}", ARTIFACT_MAIN))
        fs = payload.get("factor_space", {})
        recomputed_total = len(enumerate_factor_combinations(matrix.factors))
        checks.append(Check(
            "factor_combination_count_recomputed",
            fs.get("total_combinations") == recomputed_total
            and recomputed_total > 0,
            f"设计空间组合数 {fs.get('total_combinations')} / "
            f"重算 {recomputed_total}", ARTIFACT_MAIN))
        keys = [c.get("combination_key", "") for c in conditions]
        checks.append(Check(
            "condition_combination_keys_unique",
            bool(keys) and len(keys) == len(set(keys)),
            "条件因子组合键无重复（去重生效）", ARTIFACT_MAIN))
        pc = payload.get("pairwise_comparability", {})
        expected_pairs = len(conditions) * (len(conditions) - 1) // 2
        checks.append(Check(
            "pairwise_pair_count_matches",
            pc.get("pair_count") == expected_pairs and expected_pairs > 0,
            f"成对判定 {pc.get('pair_count')} / 期望 {expected_pairs}",
            ARTIFACT_PAIRWISE_CSV))
        comparable_pairs = [p for p in pc.get("pairs", [])
                            if p.get("comparable")]
        checks.append(Check(
            "comparable_pairs_are_single_factor",
            bool(comparable_pairs)
            and all(p.get("differing_count") == 1 for p in comparable_pairs),
            f"单因子可比对 {len(comparable_pairs)} 组", ARTIFACT_PAIRWISE_CSV))
        randomization = payload.get("randomization", {})
        cons = randomization.get("conservation", {})
        checks.append(Check(
            "allocation_conservation_ok",
            bool(cons.get("ok"))
            and cons.get("observed_sum") == matrix.total_sample_size
            and cons.get("records_count") == matrix.total_sample_size,
            f"观测和 {cons.get('observed_sum')} / 记录数 "
            f"{cons.get('records_count')} / 总数 {matrix.total_sample_size}",
            ARTIFACT_BALANCE_JSON))
        fingerprint = randomization.get("allocation_fingerprint", "")
        checks.append(Check(
            "allocation_reproducible_fixed_seed",
            bool(fingerprint)
            and fingerprint == recompute_allocation(matrix.allocation_spec),
            "固定种子复跑分配序列指纹一致", ARTIFACT_BALANCE_JSON))
        bal = payload.get("allocation_balance", {})
        checks.append(Check(
            "allocation_balance_within_tolerance",
            bool(bal.get("within_tolerance"))
            and bal.get("chi_square", -1.0) >= 0,
            f"卡方 {bal.get('chi_square')} / 容差达标 "
            f"{bal.get('within_tolerance')}", ARTIFACT_BALANCE_JSON))
        graph = payload.get("condition_graph", {})
        checks.append(Check(
            "condition_graph_nodes_match",
            len(graph.get("nodes", [])) == len(conditions)
            and len(graph.get("edges", [])) >= 1,
            f"节点 {len(graph.get('nodes', []))} / "
            f"边 {len(graph.get('edges', []))}", ARTIFACT_GRAPH_JSON))
        csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CONDITIONS_CSV)) \
            if self.store.exists(ARTIFACT_CONDITIONS_CSV) else []
        checks.append(Check(
            "conditions_csv_row_count_matches",
            len(csv_rows) == len(conditions),
            f"CSV 行数 {len(csv_rows)} / 条件数 {len(conditions)}",
            ARTIFACT_CONDITIONS_CSV))
        svg_text = self.store.read_text(ARTIFACT_GRAPH_SVG) \
            if self.store.exists(ARTIFACT_GRAPH_SVG) else ""
        checks.append(Check(
            "svg_graph_wellformed",
            svg_text.startswith("<?xml") and "<svg" in svg_text
            and svg_text.rstrip().endswith("</svg>")
            and svg_text.count("<rect") == len(conditions),
            "SVG 关系图结构合法且节点数匹配", ARTIFACT_GRAPH_SVG))
        st = self.store.read_json(ARTIFACT_SELFTEST) \
            if self.store.exists(ARTIFACT_SELFTEST) else {}
        checks.append(Check(
            "module_self_test_all_passed",
            bool(st.get("all_passed"))
            and st.get("passed") == st.get("total")
            and st.get("total", 0) >= 40,
            f"内嵌自测 {st.get('passed')}/{st.get('total')} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "data_origin_declared",
            bool(payload.get("data_origin"))
            and payload.get("data_origin") == matrix.data_origin,
            f"数据来源 {payload.get('data_origin')}", ARTIFACT_MAIN))
        errs = [i for i in payload.get("schema_issues", [])
                if i.get("level") == "error"]
        checks.append(Check(
            "no_blocking_schema_errors",
            not errs, f"error 级 schema 问题 {len(errs)} 条",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step028


# ---------------------------------------------------------------------------
# 10. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 028 condition_design：实验条件设计、对照校验与确定性随机化")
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


