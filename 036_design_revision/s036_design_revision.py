# -*- coding: utf-8 -*-
"""步骤 036/100 · design_revision（设计修订）。

规格（唯一真实来源：项目根 steps_data.py 的 num=36 记录；本模块不复制一份
看似相同的假规格）：
    职责  : 根据失败点调整设计
    输入  : 035（失败点日志）
    输出  : 设计变更记录 + v2 设计
    产物  : outputs/036_design_v2.md
    验收  : 每个失败点有「已解决/接受风险/变更设计」之一；变更影响面评估

本模块做的是一件有限、可复算、可追溯的软件工作：把「失败点清单 + 逐失败点
处置决定 + 设计依赖图」变成带三态状态机、带覆盖率、带影响面传播、带版本
指纹与变更日志的结构化记录，并据此产出 v2 设计说明。

真实实现的算法要点：
    1. 失败点 -> 处置三态状态机：状态集合恰为
       {resolved(已解决), accepted_risk(接受风险), design_change(变更设计)}；
       对每个失败点要求「恰好一个」合法处置，缺失（0 个）或多重（>1 个）
       或未知状态都判为不合格，并把每类违规显式列出。
    2. 处置覆盖率：全部输入失败点必须被覆盖；未覆盖者以清单形式显式列出，
       并给出 coverage_ratio；处置指向不存在失败点的孤立项同样显式列出。
    3. 接受风险：必须同时具备 理由(rationale) + 证据引用(evidence_ref)
       + 风险等级(risk_level ∈ 允许枚举)，三者缺一即不合格。
    4. 变更设计：必须绑定具体变更条目，条目类别限定为
       变量/指标/条件/流程 四类；每条须有前后版本取值与逐行 unified diff，
       且 before != after（真实差异），并携带版本标签。
    5. 决策一致性：处置类型与附带字段必须匹配（例如已解决不得携带风险等级
       或变更条目；接受风险不得携带变更条目；变更设计不得携带风险等级）。
    6. 变更影响面传播：以有向依赖图（边方向 = 变更影响传播方向）为基础，
       对每个变更条目的目标节点做 BFS 求最短深度，得到受影响节点集合、
       最大深度、逐条目影响闭包；并用 Kahn 拓扑排序 + DFS 三色标记做环检测，
       环路径若存在则显式列出，不静默忽略。
    7. 版本指纹：对设计状态做规范化 JSON 的 SHA-256；变更日志为 JSONL，
       每条含前后版本 diff、决策字段与逐条 SHA-256 链指针（哈希链）。
    8. 决策人 / 日期 / 证据引用校验：逐条校验非空、日期可解析、引用可追溯。

明确不做、也绝不伪装做的事：
    * 不代替研究者想出设计决策：失败点、处置、变更条目、依赖图全部来自
      ``inputs/036_input``（自检模式来自 ``selftest_inputs/``），缺输入即阻塞。
    * 不伪造上游 035 产物：``ctx.upstream(35, optional=True)`` 缺失时如实记录
      available=False 与记录数 0，绝不用合成数据补位。
    * 不把本地格式校验说成已查证，不把结构化登记说成人工审批；本步
      requires_human=True，决策由输入中的 decision_by 字段登记，程序只做校验。
    * 不把自检合成材料冒充科研证据：selftest 模式的每个产物都带 data_origin
      标记，输入文件含 SYNTHETIC 声明。

自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；文本
规范化、日期解析、编辑距离、正态 CDF、逐行 diff、图算法、指纹与全部渲染
均在本文件内联实现，可直接单跑：

    python 036_design_revision/s036_design_revision.py --self-test
    python 036_design_revision/s036_design_revision.py --selftest
    python -m research_agent run 036 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path as _Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（036_design_revision/），不是 Python 包。
# 加入项目根，使 `python 036_design_revision/s036_design_revision.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
import sys as _sys
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、允许枚举与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 36
SLUG = "design_revision"

ARTIFACT_MD = "036_design_v2.md"
ARTIFACT_DECISIONS = "036_decisions.json"
ARTIFACT_MATRIX = "036_decision_matrix.csv"
ARTIFACT_CHANGE_LOG = "036_change_log.jsonl"
ARTIFACT_IMPACT = "036_impact.json"
ARTIFACT_VERSION = "036_version.json"
ARTIFACT_VERIFICATION = "036_verification.json"
ARTIFACT_SELFTEST = "036_self_test.json"

INPUT_NAME = "036_input"
UPSTREAM_NUM = 35

MATRIX_FIELDS = [
    "failure_id", "title", "component", "severity", "disposition_count",
    "state", "state_label", "decision_by", "decided_at", "evidence_ref",
    "risk_level", "change_item_count", "consistency_issue_count", "covered",
]

# 三态处置：恰好其一，顺序固定以便渲染与自测稳定。
DISPOSITION_STATES = ("resolved", "accepted_risk", "design_change")
STATE_LABELS = {
    "resolved": "已解决",
    "accepted_risk": "接受风险",
    "design_change": "变更设计",
}

# 变更条目类别：变量 / 指标 / 条件 / 流程。
CHANGE_KINDS = ("variable", "metric", "condition", "process")
CHANGE_KIND_LABELS = {
    "variable": "变量",
    "metric": "指标",
    "condition": "条件",
    "process": "流程",
}

# 风险等级与严重度允许枚举；风险权重用于影响面复核优先级的真实计算。
RISK_LEVELS = ("low", "medium", "high", "critical")
SEVERITY_LEVELS = ("low", "medium", "high", "critical")
RISK_WEIGHT = {"low": 0.5, "medium": 1.0, "high": 1.5, "critical": 2.0}

DEFAULT_MIN_RATIONALE_CHARS = 8
DEFAULT_MAX_IMPACT_DEPTH = 12
DEFAULT_REFERENCE_DATE = "2026-01-01"

ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_RE = re.compile(r"^(\d{4})年(\d{1,2})月(\d{1,2})日?$")
YEAR_MONTH_RE = re.compile(r"^(\d{4})-(\d{1,2})$")
YEAR_RE = re.compile(r"^(\d{4})$")
ISO_DATETIME_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[T\s].*$")
TOKEN_SPLIT_RE = re.compile(r"[^0-9a-z]+")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class InputSchemaError(ValueError):
    """输入材料结构不符合本步 schema（缺字段、类型错、空清单）。"""


class DispositionStateError(ValueError):
    """三态状态机被破坏：某失败点处置数不为 1 或状态不在允许集合。"""


class CoverageError(ValueError):
    """处置覆盖率不足：存在未被覆盖的失败点。"""


class DecisionMetadataError(ValueError):
    """决策元数据不合规：决策人 / 日期 / 证据引用缺失或日期不可解析。"""


class DesignChangeError(ValueError):
    """变更设计条目不合规：缺条目、类别非法或缺前后版本差异。"""


class DependencyGraphError(ValueError):
    """依赖图不合规：节点重复或边端点不在节点集合内。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（供 CLI 严格模式使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class FailurePoint:
    """一个来自上游/录入的失败点。

    ``component`` 用于把失败点关联到依赖图节点；``id`` 是状态机与覆盖率
    计算的主键。所有内容来自输入材料，程序不生成失败点描述。
    """

    id: str = ""
    title: str = ""
    component: str = ""
    source: str = ""
    severity: str = ""
    observed_at: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "component": self.component,
            "source": self.source,
            "severity": self.severity,
            "observed_at": self.observed_at,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailurePoint":
        return cls(
            id=str(payload.get("id", "")),
            title=str(payload.get("title", "")),
            component=str(payload.get("component", "")),
            source=str(payload.get("source", "")),
            severity=str(payload.get("severity", "")),
            observed_at=str(payload.get("observed_at", "")),
            description=str(payload.get("description", "")),
        )

    @property
    def normalized_component(self) -> str:
        return normalize_token(self.component)


@dataclass
class ChangeItem:
    """一条具体的设计变更条目。

    ``kind`` 必须落在变量/指标/条件/流程四类之一；``target`` 是依赖图节点
    标识；``before``/``after`` 是前后版本取值，程序据此生成逐行 diff。
    """

    item_id: str = ""
    kind: str = ""
    target: str = ""
    before: str = ""
    after: str = ""
    before_version: str = ""
    after_version: str = ""
    rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "kind": self.kind,
            "target": self.target,
            "before": self.before,
            "after": self.after,
            "before_version": self.before_version,
            "after_version": self.after_version,
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeItem":
        return cls(
            item_id=str(payload.get("item_id", "")),
            kind=str(payload.get("kind", "")),
            target=str(payload.get("target", "")),
            before=str(payload.get("before", "")),
            after=str(payload.get("after", "")),
            before_version=str(payload.get("before_version", "")),
            after_version=str(payload.get("after_version", "")),
            rationale=str(payload.get("rationale", "")),
        )

    @property
    def kind_label(self) -> str:
        return CHANGE_KIND_LABELS.get(self.kind, self.kind)

    @property
    def is_real_change(self) -> bool:
        return self.before.strip() != self.after.strip()


@dataclass
class Disposition:
    """一个失败点的处置决定（三态之一）。

    决策人、日期、证据引用是必填元数据；不同状态要求不同附带字段，
    由 validate_consistency() 逐条核对，避免「类型与字段不匹配」。
    """

    failure_id: str = ""
    state: str = ""
    decision_by: str = ""
    decided_at: str = ""
    evidence_ref: str = ""
    rationale: str = ""
    risk_level: str = ""
    resolution_note: str = ""
    changes: list[ChangeItem] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_id": self.failure_id,
            "state": self.state,
            "decision_by": self.decision_by,
            "decided_at": self.decided_at,
            "evidence_ref": self.evidence_ref,
            "rationale": self.rationale,
            "risk_level": self.risk_level,
            "resolution_note": self.resolution_note,
            "changes": [c.to_dict() for c in self.changes],
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Disposition":
        raw_changes = payload.get("changes", [])
        if not isinstance(raw_changes, (list, tuple)):
            raise InputSchemaError("disposition.changes 必须是列表")
        changes: list[ChangeItem] = []
        for item in raw_changes:
            if isinstance(item, Mapping):
                changes.append(ChangeItem.from_dict(item))
            else:
                changes.append(ChangeItem(before=str(item)))
        return cls(
            failure_id=str(payload.get("failure_id", "")),
            state=str(payload.get("state", "")),
            decision_by=str(payload.get("decision_by", "")),
            decided_at=str(payload.get("decided_at", "")),
            evidence_ref=str(payload.get("evidence_ref", "")),
            rationale=str(payload.get("rationale", "")),
            risk_level=str(payload.get("risk_level", "")),
            resolution_note=str(payload.get("resolution_note", "")),
            changes=changes,
            notes=str(payload.get("notes", "")),
        )

    @property
    def state_label(self) -> str:
        return STATE_LABELS.get(self.state, self.state)


@dataclass
class CoverageReport:
    """处置覆盖率的可复算结果。

    ``uncovered`` 显式列出未被覆盖的失败点 id；``orphan`` 显式列出
    指向不存在失败点的孤立处置；``coverage_ratio`` 为已覆盖 / 总数。
    """

    failure_ids: list[str] = field(default_factory=list)
    disposition_ids: list[str] = field(default_factory=list)
    covered: list[str] = field(default_factory=list)
    uncovered: list[str] = field(default_factory=list)
    orphan: list[str] = field(default_factory=list)
    coverage_ratio: float = 0.0
    total: int = 0
    covered_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_ids": list(self.failure_ids),
            "disposition_ids": list(self.disposition_ids),
            "covered": list(self.covered),
            "uncovered": list(self.uncovered),
            "orphan": list(self.orphan),
            "coverage_ratio": self.coverage_ratio,
            "total": self.total,
            "covered_count": self.covered_count,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageReport":
        return cls(
            failure_ids=[str(x) for x in payload.get("failure_ids", [])],
            disposition_ids=[str(x) for x in payload.get("disposition_ids", [])],
            covered=[str(x) for x in payload.get("covered", [])],
            uncovered=[str(x) for x in payload.get("uncovered", [])],
            orphan=[str(x) for x in payload.get("orphan", [])],
            coverage_ratio=float(payload.get("coverage_ratio", 0.0)),
            total=int(payload.get("total", 0)),
            covered_count=int(payload.get("covered_count", 0)),
        )


@dataclass
class ImpactAssessment:
    """变更影响面传播评估结果。

    ``depths`` 保存每个可达节点距最近变更源的最短边数（BFS）；
    ``affected_nodes`` 为深度 > 0 的节点；``cycles`` 为 DFS 三色检测到的
    环路径；``topological_order`` 为 Kahn 排序结果，``has_cycle`` 表示
    图中是否存在环。
    """

    start_nodes: list[str] = field(default_factory=list)
    unmapped_targets: list[str] = field(default_factory=list)
    depths: dict[str, int] = field(default_factory=dict)
    affected_nodes: list[str] = field(default_factory=list)
    reachable_count: int = 0
    max_depth: int = 0
    cycles: list[list[str]] = field(default_factory=list)
    has_cycle: bool = False
    topological_order: list[str] = field(default_factory=list)
    per_change: list[dict[str, Any]] = field(default_factory=list)
    impact_scores: dict[str, float] = field(default_factory=dict)
    changed_target_count: int = 0
    cycle_detection_performed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_nodes": list(self.start_nodes),
            "unmapped_targets": list(self.unmapped_targets),
            "depths": dict(self.depths),
            "affected_nodes": list(self.affected_nodes),
            "reachable_count": self.reachable_count,
            "max_depth": self.max_depth,
            "cycles": [list(c) for c in self.cycles],
            "has_cycle": self.has_cycle,
            "topological_order": list(self.topological_order),
            "per_change": list(self.per_change),
            "impact_scores": dict(self.impact_scores),
            "changed_target_count": self.changed_target_count,
            "cycle_detection_performed": self.cycle_detection_performed,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ImpactAssessment":
        return cls(
            start_nodes=[str(x) for x in payload.get("start_nodes", [])],
            unmapped_targets=[str(x) for x in payload.get("unmapped_targets", [])],
            depths={str(k): int(v) for k, v in payload.get("depths", {}).items()},
            affected_nodes=[str(x) for x in payload.get("affected_nodes", [])],
            reachable_count=int(payload.get("reachable_count", 0)),
            max_depth=int(payload.get("max_depth", 0)),
            cycles=[[str(x) for x in c] for c in payload.get("cycles", [])],
            has_cycle=bool(payload.get("has_cycle", False)),
            topological_order=[str(x) for x in payload.get("topological_order", [])],
            per_change=[dict(x) for x in payload.get("per_change", [])],
            impact_scores={str(k): float(v)
                           for k, v in payload.get("impact_scores", {}).items()},
            changed_target_count=int(payload.get("changed_target_count", 0)),
            cycle_detection_performed=bool(payload.get("cycle_detection_performed", True)),
        )


@dataclass
class VersionInfo:
    """版本指纹与变更日志摘要。

    ``base_fingerprint`` 是 v1 设计状态的规范化 SHA-256；
    ``final_fingerprint`` 取变更日志哈希链末端；``change_log_sha256``
    是整个变更日志的摘要，供完整性复核。
    """

    from_version: str = ""
    to_version: str = ""
    base_fingerprint: str = ""
    final_fingerprint: str = ""
    change_count: int = 0
    change_log_sha256: str = ""
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_version": self.from_version,
            "to_version": self.to_version,
            "base_fingerprint": self.base_fingerprint,
            "final_fingerprint": self.final_fingerprint,
            "change_count": self.change_count,
            "change_log_sha256": self.change_log_sha256,
            "generated_at": self.generated_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "VersionInfo":
        return cls(
            from_version=str(payload.get("from_version", "")),
            to_version=str(payload.get("to_version", "")),
            base_fingerprint=str(payload.get("base_fingerprint", "")),
            final_fingerprint=str(payload.get("final_fingerprint", "")),
            change_count=int(payload.get("change_count", 0)),
            change_log_sha256=str(payload.get("change_log_sha256", "")),
            generated_at=str(payload.get("generated_at", "")),
        )


@dataclass
class DesignRevisionDataset:
    """本步输入的聚合模型。

    全部字段来自 ``036_input``（外加框架登记的数据来源标记与可选上游
    可用性）。派生的邻接表、分析结果、影响面不存进本 dataclass，
    以保证 to_dict / from_dict 往返严格一致。
    """

    project_title: str = ""
    from_version: str = ""
    to_version: str = ""
    reference_date: str = ""
    failure_points: list[FailurePoint] = field(default_factory=list)
    dispositions: list[Disposition] = field(default_factory=list)
    nodes: list[str] = field(default_factory=list)
    edges: list[tuple[str, str]] = field(default_factory=list)
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    upstream_available: bool = False
    upstream_record_count: int = 0
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "from_version": self.from_version,
            "to_version": self.to_version,
            "reference_date": self.reference_date,
            "failure_points": [x.to_dict() for x in self.failure_points],
            "dispositions": [x.to_dict() for x in self.dispositions],
            "nodes": list(self.nodes),
            "edges": [list(e) for e in self.edges],
            "synthetic": self.synthetic,
            "notice": self.notice,
            "data_origin": self.data_origin,
            "upstream_available": self.upstream_available,
            "upstream_record_count": self.upstream_record_count,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DesignRevisionDataset":
        fps = payload.get("failure_points", [])
        ds = payload.get("dispositions", [])
        failure_points: list[FailurePoint] = []
        for item in fps:
            if isinstance(item, Mapping):
                failure_points.append(FailurePoint.from_dict(item))
            else:
                failure_points.append(FailurePoint(id=str(item)))
        dispositions: list[Disposition] = []
        for item in ds:
            if isinstance(item, Mapping):
                dispositions.append(Disposition.from_dict(item))
            else:
                dispositions.append(Disposition(failure_id=str(item)))
        edges: list[tuple[str, str]] = []
        for e in payload.get("edges", []):
            if isinstance(e, (list, tuple)) and len(e) == 2:
                edges.append((str(e[0]), str(e[1])))
            elif isinstance(e, Mapping):
                edges.append((str(e.get("from", "")), str(e.get("to", ""))))
        return cls(
            project_title=str(payload.get("project_title", "")),
            from_version=str(payload.get("from_version", "")),
            to_version=str(payload.get("to_version", "")),
            reference_date=str(payload.get("reference_date", "")),
            failure_points=failure_points,
            dispositions=dispositions,
            nodes=[str(x) for x in payload.get("nodes", [])],
            edges=edges,
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            upstream_available=bool(payload.get("upstream_available", False)),
            upstream_record_count=int(payload.get("upstream_record_count", 0)),
            config=dict(payload.get("config", {})),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化、日期解析与小型数值内核（全部内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格，并去掉首尾空白。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKC 归一化 + casefold，用于稳定的标识比较。"""
    return unicodedata.normalize("NFKC", str(text)).casefold()


def normalize_token(text: str) -> str:
    """把任意标签规范化为以点分隔的小写 token 串。"""
    folded = fold_unicode(text).strip()
    return TOKEN_SPLIT_RE.sub(".", folded).strip(".")


def slugify(text: str, max_length: int = 60) -> str:
    """把标题转成以连字符分隔的稳定短名。"""
    token = normalize_token(text).replace(".", "-")
    return token[:max_length] or "unnamed"


def parse_date(raw: Any) -> date:
    """解析多种常见日期写法为 date。

    支持 ISO 日期、斜杠日期、中文年月日、年月、纯年份以及带时间的 ISO
    字符串。非法日历日期（例如 2 月 30 日）会抛 DecisionMetadataError，
    而不是静默返回一个看似合法的近似值。
    """
    text = normalize_whitespace(raw)
    if not text:
        raise DecisionMetadataError("日期为空，无法解析")
    groups: tuple[int, int, int] | None = None
    for pattern in (ISO_DATE_RE, SLASH_DATE_RE, CN_DATE_RE):
        match = pattern.match(text)
        if match:
            groups = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
            break
    if groups is None:
        match = YEAR_MONTH_RE.match(text)
        if match:
            groups = (int(match.group(1)), int(match.group(2)), 1)
    if groups is None:
        match = YEAR_RE.match(text)
        if match:
            groups = (int(match.group(1)), 1, 1)
    if groups is None:
        match = ISO_DATETIME_RE.match(text)
        if match:
            groups = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if groups is None:
        raise DecisionMetadataError(f"无法解析日期：{text!r}")
    year, month, day = groups
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise DecisionMetadataError(f"非法日历日期：{text!r}") from exc


def levenshtein(left: str, right: str) -> int:
    """标准 Levenshtein 编辑距离，双行 DP 实现。"""
    a, b = str(left), str(right)
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[len(b)]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度：1 - 距离 / 较长串长度。"""
    a, b = str(left), str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def token_jaccard(left: str, right: str) -> float:
    """词级 Jaccard 相似度，用于变更前后文本的粗糙度量化。"""
    sa = {w for w in TOKEN_SPLIT_RE.split(fold_unicode(left)) if w}
    sb = {w for w in TOKEN_SPLIT_RE.split(fold_unicode(right)) if w}
    if not sa and not sb:
        return 1.0
    union = sa | sb
    if not union:
        return 1.0
    return len(sa & sb) / len(union)


def normal_cdf(z: float) -> float:
    """标准正态 CDF，用标准库 math.erf 实现（非查表、非近似常数）。"""
    return 0.5 * (1.0 + math.erf(float(z) / math.sqrt(2.0)))


def priority_score(risk_level: str, depth: int) -> float:
    """把风险等级与影响深度合成为 [0,1] 区间的复核优先级。

    z 分数 = 风险权重 - 0.35 * 深度，再经正态 CDF 平滑。深度越大优先级
    越低，体现影响随传播衰减；风险等级越高基线越高。这是真实可复算的
    数值计算，不是写死的排序表。
    """
    base = RISK_WEIGHT.get(risk_level, 1.0)
    z = base - 0.35 * int(depth)
    return round(normal_cdf(z), 6)


def canonical_fingerprint(obj: Any) -> str:
    """对任意结构做规范化 JSON 后的 SHA-256（固定排序键，字节级稳定）。"""
    return io.sha256_obj(obj)


def unified_diff(before: str, after: str) -> str:
    """逐行 LCS diff，输出带 '  ' / '- ' / '+ ' 前缀的统一差异文本。

    用动态规划求最长公共子序列并回溯，得到确定性的最小编辑脚本；
    前后版本取值的差异因此可以逐行复核。
    """
    a = str(before).splitlines()
    b = str(after).splitlines()
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            if a[i] == b[j]:
                dp[i][j] = dp[i + 1][j + 1] + 1
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])
    out: list[str] = []
    i = j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append("  " + a[i])
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            out.append("- " + a[i])
            i += 1
        else:
            out.append("+ " + b[j])
            j += 1
    while i < n:
        out.append("- " + a[i])
        i += 1
    while j < m:
        out.append("+ " + b[j])
        j += 1
    return "\n".join(out)


def diff_stats(before: str, after: str) -> dict[str, Any]:
    """统计 diff 的新增/删除/未变行数以及前后文本相似度。"""
    lines = unified_diff(before, after).splitlines()
    added = sum(1 for line in lines if line.startswith("+ "))
    removed = sum(1 for line in lines if line.startswith("- "))
    unchanged = sum(1 for line in lines if line.startswith("  "))
    return {
        "added": added,
        "removed": removed,
        "unchanged": unchanged,
        "changed": added + removed,
        "similarity": round(normalized_similarity(before, after), 6),
        "token_jaccard": round(token_jaccard(before, after), 6),
    }


# ---------------------------------------------------------------------------
# 4. 有向依赖图算法：邻接表、BFS 深度、环检测、拓扑排序
# ---------------------------------------------------------------------------


def build_adjacency(nodes: Sequence[str],
                    edges: Sequence[tuple[str, str]]) -> dict[str, list[str]]:
    """由节点与有向边构造邻接表；边方向表示变更影响的传播方向。

    重复节点、端点不在节点集合内的边都会抛 DependencyGraphError，
    不允许静默丢弃非法边。
    """
    node_list = [str(x) for x in nodes]
    node_set = set(node_list)
    if len(node_set) != len(node_list):
        raise DependencyGraphError("依赖图节点重复")
    adjacency: dict[str, list[str]] = {n: [] for n in node_list}
    for src_raw, dst_raw in edges:
        src, dst = str(src_raw), str(dst_raw)
        if src not in node_set or dst not in node_set:
            raise DependencyGraphError(f"依赖边端点不在节点集合内：{src} -> {dst}")
        if dst not in adjacency[src]:
            adjacency[src].append(dst)
    for node in adjacency:
        adjacency[node].sort()
    return adjacency


def reverse_adjacency(adjacency: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """求反向邻接表，供上游依赖追溯使用。"""
    reversed_map: dict[str, list[str]] = {n: [] for n in adjacency}
    for src, targets in adjacency.items():
        for dst in targets:
            reversed_map[dst].append(src)
    for node in reversed_map:
        reversed_map[node].sort()
    return reversed_map


def bfs_depths(adjacency: Mapping[str, Sequence[str]],
               starts: Sequence[str]) -> dict[str, int]:
    """从一组源节点做 BFS，返回每个可达节点的最短深度。

    源节点深度为 0；未知源节点（不在图中）会被过滤，由调用方显式记录
    为未映射目标。使用队列保证得到的是最短边数而非任意路径长度。
    """
    known = set(adjacency)
    frontier = sorted({s for s in starts if s in known})
    depths: dict[str, int] = {s: 0 for s in frontier}
    queue: deque[str] = deque(frontier)
    while queue:
        node = queue.popleft()
        for successor in sorted(adjacency[node]):
            if successor not in depths:
                depths[successor] = depths[node] + 1
                queue.append(successor)
    return depths


def detect_cycles(adjacency: Mapping[str, Sequence[str]]) -> list[list[str]]:
    """DFS 三色标记检测有向环，返回规范化后的环路径列表。

    每个环旋转到字典序最小节点开头并去重，保证结果确定；环路径首尾
    重复同一节点以便阅读。此函数始终在影响面评估中被调用。
    """
    color: dict[str, int] = {n: 0 for n in adjacency}
    stack: list[str] = []
    found: list[list[str]] = []

    def visit(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for successor in adjacency[node]:
            if color[successor] == 0:
                visit(successor)
            elif color[successor] == 1:
                start = stack.index(successor)
                found.append(stack[start:] + [successor])
        stack.pop()
        color[node] = 2

    for node in sorted(adjacency):
        if color[node] == 0:
            visit(node)

    seen: set[tuple[str, ...]] = set()
    cycles: list[list[str]] = []
    for cycle in found:
        core = cycle[:-1] if len(cycle) > 1 and cycle[0] == cycle[-1] else cycle
        if not core:
            continue
        k = core.index(min(core))
        canon = tuple(core[k:] + core[:k])
        if canon in seen:
            continue
        seen.add(canon)
        cycles.append(list(canon) + [canon[0]])
    cycles.sort(key=lambda c: (len(c), c))
    return cycles


def topological_order(adjacency: Mapping[str, Sequence[str]]) -> tuple[list[str], bool]:
    """Kahn 拓扑排序；返回 (排序结果, 是否存在环)。

    存在环时排序结果只覆盖无环部分，has_cycle=True 如实报告，
    不做「看起来全绿」的静默兜底。
    """
    indegree: dict[str, int] = {n: 0 for n in adjacency}
    for src in adjacency:
        for dst in adjacency[src]:
            indegree[dst] += 1
    ready = sorted(n for n, d in indegree.items() if d == 0)
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for successor in adjacency[node]:
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
        ready.sort()
    return order, len(order) != len(adjacency)


def compute_impact_scores(depths: Mapping[str, int],
                          risk_level: str) -> dict[str, float]:
    """按 (风险等级, 深度) 为每个受影响节点计算复核优先级。"""
    return {node: priority_score(risk_level, depth)
            for node, depth in sorted(depths.items())}


# ---------------------------------------------------------------------------
# 5. 三态状态机、覆盖率与决策一致性校验
# ---------------------------------------------------------------------------


def classify_disposition_states(
        dispositions: Sequence[Disposition]) -> dict[str, list[str]]:
    """按 failure_id 分组，列出每个失败点被赋予的处置状态。"""
    grouped: dict[str, list[str]] = {}
    for disp in dispositions:
        grouped.setdefault(disp.failure_id, []).append(disp.state)
    return {key: sorted(states) for key, states in sorted(grouped.items())}


def evaluate_state_machine(failure_ids: Sequence[str],
                           classification: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    """判定每个失败点是否「恰好一个合法处置」，并显式列出四类违规。"""
    ids = list(failure_ids)
    missing = [f for f in ids if len(classification.get(f, [])) == 0]
    multiple = [f for f in ids if len(classification.get(f, [])) > 1]
    unknown = sorted({state for states in classification.values()
                      for state in states if state not in DISPOSITION_STATES})
    exactly_one = sum(
        1 for f in ids
        if len(classification.get(f, [])) == 1
        and classification[f][0] in DISPOSITION_STATES
    )
    return {
        "missing_ids": missing,
        "multiple_ids": multiple,
        "unknown_states": unknown,
        "exactly_one_count": exactly_one,
        "total_failure_points": len(ids),
    }


def require_valid_state_machine(evaluation: Mapping[str, Any]) -> None:
    """严格版：状态机存在任何违规即抛 DispositionStateError。"""
    if evaluation["missing_ids"] or evaluation["multiple_ids"] \
            or evaluation["unknown_states"]:
        raise DispositionStateError(
            "三态状态机违规：缺失=%s 多重=%s 未知状态=%s" % (
                evaluation["missing_ids"], evaluation["multiple_ids"],
                evaluation["unknown_states"]))


def compute_coverage(failure_ids: Sequence[str],
                     disposition_ids: Sequence[str]) -> CoverageReport:
    """计算处置覆盖率；未覆盖与孤立处置都显式列出。"""
    fset, dset = set(failure_ids), set(disposition_ids)
    covered = sorted(fset & dset)
    uncovered = sorted(fset - dset)
    orphan = sorted(dset - fset)
    ratio = (len(covered) / len(fset)) if fset else 0.0
    return CoverageReport(
        failure_ids=list(failure_ids),
        disposition_ids=list(disposition_ids),
        covered=covered,
        uncovered=uncovered,
        orphan=orphan,
        coverage_ratio=round(ratio, 6),
        total=len(fset),
        covered_count=len(covered),
    )


def require_coverage_complete(coverage: CoverageReport) -> None:
    """严格版：存在未覆盖失败点即抛 CoverageError。"""
    if coverage.uncovered:
        raise CoverageError("未覆盖失败点：" + ", ".join(coverage.uncovered))


def validate_accepted_risk(disp: Disposition,
                           config: Mapping[str, Any]) -> list[str]:
    """接受风险：理由 + 证据引用 + 风险等级，缺一记录一条问题。"""
    issues: list[str] = []
    min_chars = int(config.get("min_rationale_chars", DEFAULT_MIN_RATIONALE_CHARS))
    if len(disp.rationale.strip()) < min_chars:
        issues.append("accepted_risk_missing_rationale")
    if not disp.evidence_ref.strip():
        issues.append("accepted_risk_missing_evidence_ref")
    if disp.risk_level not in RISK_LEVELS:
        issues.append("accepted_risk_invalid_risk_level")
    return issues


def validate_design_change(disp: Disposition,
                           config: Mapping[str, Any]) -> list[str]:
    """变更设计：须绑定具体条目、类别合法、前后版本有真实差异。"""
    issues: list[str] = []
    if not disp.changes:
        issues.append("design_change_missing_change_items")
        return issues
    seen: set[str] = set()
    for change in disp.changes:
        if change.kind not in CHANGE_KINDS:
            issues.append(f"change_item_invalid_kind:{change.item_id}")
        if not change.target.strip():
            issues.append(f"change_item_missing_target:{change.item_id}")
        if change.item_id in seen:
            issues.append(f"change_item_duplicate_id:{change.item_id}")
        seen.add(change.item_id)
        if not change.before_version.strip() or not change.after_version.strip():
            issues.append(f"change_item_missing_version_tags:{change.item_id}")
        if not change.is_real_change:
            issues.append(f"change_item_no_before_after_diff:{change.item_id}")
        if not unified_diff(change.before, change.after).strip():
            issues.append(f"change_item_diff_empty:{change.item_id}")
    return issues


def validate_metadata(disp: Disposition,
                      config: Mapping[str, Any]) -> list[str]:
    """决策人 / 日期 / 证据引用校验；日期须可解析。"""
    issues: list[str] = []
    if not disp.decision_by.strip():
        issues.append("missing_decision_by")
    if not disp.decided_at.strip():
        issues.append("missing_decided_at")
    else:
        try:
            parse_date(disp.decided_at)
        except DecisionMetadataError:
            issues.append("unparseable_decided_at")
    if not disp.evidence_ref.strip():
        issues.append("missing_evidence_ref")
    return issues


def validate_consistency(disp: Disposition,
                         config: Mapping[str, Any]) -> list[str]:
    """决策一致性：处置类型与附带字段必须匹配。"""
    issues: list[str] = []
    has_changes = len(disp.changes) > 0
    has_risk = bool(disp.risk_level)
    state = disp.state
    if state == "resolved":
        if has_risk:
            issues.append("resolved_must_not_carry_risk_level")
        if has_changes:
            issues.append("resolved_must_not_carry_change_items")
        if not disp.resolution_note.strip() and not disp.rationale.strip():
            issues.append("resolved_requires_resolution_note_or_rationale")
    elif state == "accepted_risk":
        issues.extend(validate_accepted_risk(disp, config))
        if has_changes:
            issues.append("accepted_risk_must_not_carry_change_items")
    elif state == "design_change":
        issues.extend(validate_design_change(disp, config))
        if has_risk:
            issues.append("design_change_must_not_carry_risk_level")
    else:
        issues.append("unknown_disposition_state")
    return issues


def require_accepted_risk_complete(disp: Disposition,
                                   config: Mapping[str, Any]) -> None:
    """严格版：接受风险字段不全即抛 DecisionMetadataError。"""
    problems = validate_accepted_risk(disp, config)
    if problems:
        raise DecisionMetadataError("接受风险字段不合规：" + ", ".join(problems))


def require_design_change_complete(disp: Disposition,
                                   config: Mapping[str, Any]) -> None:
    """严格版：变更设计条目不合规即抛 DesignChangeError。"""
    problems = validate_design_change(disp, config)
    if problems:
        raise DesignChangeError("变更设计条目不合规：" + ", ".join(problems))


def require_metadata_complete(disp: Disposition,
                              config: Mapping[str, Any]) -> None:
    """严格版：决策元数据不全即抛 DecisionMetadataError。"""
    problems = validate_metadata(disp, config)
    if problems:
        raise DecisionMetadataError("决策元数据不合规：" + ", ".join(problems))


def analyze_dispositions(failure_points: Sequence[FailurePoint],
                         dispositions: Sequence[Disposition],
                         config: Mapping[str, Any]) -> dict[str, Any]:
    """汇总三态状态机、覆盖率、一致性与元数据校验结果。

    返回纯计算结果字典，供渲染与验收断言共同使用；不在此处抛异常，
    以便把「未覆盖」「多重」「字段缺失」等问题显式写进产物。
    """
    ids = [fp.id for fp in failure_points]
    classification = classify_disposition_states(dispositions)
    state_machine = evaluate_state_machine(ids, classification)
    coverage = compute_coverage(ids, [d.failure_id for d in dispositions])
    consistency: list[dict[str, str]] = []
    metadata: list[dict[str, str]] = []
    for disp in dispositions:
        for problem in validate_consistency(disp, config):
            consistency.append({
                "failure_id": disp.failure_id,
                "state": disp.state,
                "issue": problem,
            })
        for problem in validate_metadata(disp, config):
            metadata.append({
                "failure_id": disp.failure_id,
                "state": disp.state,
                "issue": problem,
            })
    valid = (
        not state_machine["missing_ids"]
        and not state_machine["multiple_ids"]
        and not state_machine["unknown_states"]
        and not coverage.uncovered
        and not coverage.orphan
        and not consistency
        and not metadata
    )
    return {
        "failure_ids": ids,
        "classification": classification,
        "state_machine": state_machine,
        "coverage": coverage,
        "consistency_issues": consistency,
        "metadata_issues": metadata,
        "exactly_one_count": state_machine["exactly_one_count"],
        "valid": valid,
    }


# ---------------------------------------------------------------------------
# 6. 变更影响面传播评估
# ---------------------------------------------------------------------------


def collect_design_changes(
        dispositions: Sequence[Disposition]) -> list[tuple[Disposition, ChangeItem]]:
    """收集所有 design_change 处置下的变更条目及其所属处置。"""
    pairs: list[tuple[Disposition, ChangeItem]] = []
    for disp in dispositions:
        if disp.state == "design_change":
            for change in disp.changes:
                pairs.append((disp, change))
    return pairs


def assess_impact(dispositions: Sequence[Disposition],
                  adjacency: Mapping[str, Sequence[str]],
                  config: Mapping[str, Any]) -> ImpactAssessment:
    """从变更目标出发做 BFS 影响面传播，并做环检测与拓扑排序。

    未映射到图节点的变更目标会被显式列为 unmapped_targets，不静默忽略；
    即使图中存在环，BFS 深度仍可计算，环路径与 has_cycle 一并如实记录。
    """
    pairs = collect_design_changes(dispositions)
    targets = sorted({change.target for _, change in pairs})
    known = set(adjacency)
    mapped = [t for t in targets if t in known]
    unmapped = [t for t in targets if t not in known]
    depths = bfs_depths(adjacency, mapped)
    affected = sorted(node for node, depth in depths.items() if depth > 0)
    max_depth = max(depths.values()) if depths else 0
    cycles = detect_cycles(adjacency)
    order, has_cycle = topological_order(adjacency)
    per_change: list[dict[str, Any]] = []
    for disp, change in pairs:
        own = bfs_depths(adjacency, [change.target]) if change.target in known else {}
        per_change.append({
            "item_id": change.item_id,
            "failure_id": disp.failure_id,
            "target": change.target,
            "kind": change.kind,
            "kind_label": change.kind_label,
            "reachable": sorted(own),
            "affected": sorted(node for node, depth in own.items() if depth > 0),
            "max_depth": max(own.values()) if own else 0,
            "mapped": change.target in known,
        })
    scores = compute_impact_scores(depths, "high")
    return ImpactAssessment(
        start_nodes=mapped,
        unmapped_targets=unmapped,
        depths=dict(depths),
        affected_nodes=affected,
        reachable_count=len(depths),
        max_depth=max_depth,
        cycles=cycles,
        has_cycle=has_cycle,
        topological_order=order,
        per_change=per_change,
        impact_scores=scores,
        changed_target_count=len(mapped),
        cycle_detection_performed=True,
    )


# ---------------------------------------------------------------------------
# 7. 版本指纹与变更日志哈希链
# ---------------------------------------------------------------------------


def compute_fingerprint(dataset: DesignRevisionDataset) -> str:
    """v1 设计状态的规范化 SHA-256 指纹。"""
    return canonical_fingerprint(dataset.to_dict())


def build_change_log(dispositions: Sequence[Disposition],
                     base_fingerprint: str,
                     from_version: str,
                     to_version: str) -> list[dict[str, Any]]:
    """为每条变更条目生成一条 JSONL 记录，并串成 SHA-256 哈希链。

    每条记录含前后版本取值、逐行 diff、决策字段与 prev_record_sha256；
    record_sha256 对整条记录（含链指针）计算，使篡改可被发现。
    """
    records: list[dict[str, Any]] = []
    previous = base_fingerprint
    seq = 0
    for disp in dispositions:
        if disp.state != "design_change":
            continue
        for change in disp.changes:
            seq += 1
            body: dict[str, Any] = {
                "seq": seq,
                "failure_id": disp.failure_id,
                "item_id": change.item_id,
                "kind": change.kind,
                "kind_label": change.kind_label,
                "target": change.target,
                "before": change.before,
                "after": change.after,
                "before_version": change.before_version or from_version,
                "after_version": change.after_version or to_version,
                "from_version": from_version,
                "to_version": to_version,
                "diff": unified_diff(change.before, change.after),
                "decision_by": disp.decision_by,
                "decided_at": disp.decided_at,
                "evidence_ref": disp.evidence_ref,
                "state": disp.state,
                "rationale": change.rationale,
                "prev_record_sha256": previous,
            }
            digest = io.sha256_obj(body)
            body["record_sha256"] = digest
            records.append(body)
            previous = digest
    return records


def verify_change_log_chain(records: Sequence[Mapping[str, Any]],
                            base_fingerprint: str) -> bool:
    """复核变更日志哈希链：逐条重算 SHA-256 并核对前驱指针。"""
    previous = base_fingerprint
    for record in records:
        body = {key: value for key, value in record.items()
                if key != "record_sha256"}
        if body.get("prev_record_sha256") != previous:
            return False
        if io.sha256_obj(body) != record.get("record_sha256"):
            return False
        previous = str(record.get("record_sha256", ""))
    return True


def build_version_info(dataset: DesignRevisionDataset,
                       change_log: Sequence[Mapping[str, Any]],
                       base_fingerprint: str) -> VersionInfo:
    """由基线与变更日志生成版本指纹摘要。"""
    final = (str(change_log[-1]["record_sha256"])
             if change_log else base_fingerprint)
    return VersionInfo(
        from_version=dataset.from_version,
        to_version=dataset.to_version,
        base_fingerprint=base_fingerprint,
        final_fingerprint=final,
        change_count=len(change_log),
        change_log_sha256=io.sha256_obj(list(change_log)),
        generated_at=io.utc_now_iso(),
    )


def cross_check_upstream(failure_points: Sequence[FailurePoint],
                         upstream_records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """可选上游 035 交叉核对。

    上游可用时按标识比对失败点；不可用时如实记录，不伪造记录、不把
    「未核对」说成「已核对通过」。
    """
    ids = {fp.id for fp in failure_points}
    if not upstream_records:
        return {
            "available": False,
            "upstream_count": 0,
            "matched_ids": [],
            "unmatched_ids": [],
            "note": "上游 035 产物不可用，未做交叉核对（如实记录）",
        }
    upstream_ids: set[str] = set()
    for record in upstream_records:
        for key in ("failure_id", "id", "point_id"):
            value = record.get(key)
            if isinstance(value, str) and value.strip():
                upstream_ids.add(value.strip())
                break
    return {
        "available": True,
        "upstream_count": len(upstream_records),
        "matched_ids": sorted(ids & upstream_ids),
        "unmatched_ids": sorted(ids - upstream_ids),
        "note": "已按失败点标识与上游 035 记录交叉核对",
    }


# ---------------------------------------------------------------------------
# 8. 配置、输入装载与数据血缘
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """方法学参数默认值，可被 ctx.config_value() 覆盖。"""
    return {
        "min_rationale_chars": int(ctx.config_value(
            "min_rationale_chars", DEFAULT_MIN_RATIONALE_CHARS)),
        "max_impact_depth": int(ctx.config_value(
            "max_impact_depth", DEFAULT_MAX_IMPACT_DEPTH)),
        "require_metadata": bool(ctx.config_value("require_metadata", True)),
        "reference_date_override": str(ctx.config_value(
            "design_reference_date", "")),
    }


def reference_date_of(dataset: DesignRevisionDataset,
                      config: Mapping[str, Any]) -> date:
    """解析参考日期：优先配置覆盖，其次输入字段；缺失即报错不兜底。"""
    raw = (config.get("reference_date_override") or dataset.reference_date).strip()
    if not raw:
        raise InputSchemaError("缺少参考日期 reference_date，无法生成可复核记录")
    return parse_date(raw)


def _coerce_graph(raw: Mapping[str, Any]) -> tuple[list[str], list[tuple[str, str]]]:
    """把输入中的 dependency_graph 强制转换为节点与边列表。"""
    nodes_raw = raw.get("nodes", [])
    edges_raw = raw.get("edges", [])
    if not isinstance(nodes_raw, (list, tuple)) or not nodes_raw:
        raise InputSchemaError("dependency_graph.nodes 必须是非空列表")
    nodes = [str(x) for x in nodes_raw]
    if len(set(nodes)) != len(nodes):
        raise DependencyGraphError("依赖图节点重复")
    if not isinstance(edges_raw, (list, tuple)):
        raise InputSchemaError("dependency_graph.edges 必须是列表")
    edges: list[tuple[str, str]] = []
    for edge in edges_raw:
        if isinstance(edge, (list, tuple)) and len(edge) == 2:
            edges.append((str(edge[0]), str(edge[1])))
        elif isinstance(edge, Mapping):
            edges.append((str(edge.get("from", "")), str(edge.get("to", ""))))
        else:
            raise DependencyGraphError(f"无法解析依赖边：{edge!r}")
    return nodes, edges


def load_036_input(ctx: Any) -> tuple[DesignRevisionDataset, list[dict[str, Any]]]:
    """装载本步输入，并诚实记录可选上游 035 的可用性。

    使用 ``ctx.require_input('036_input', kind='json')`` 读取真实录入材料；
    selftest 模式来自 selftest_inputs/，real 模式来自 inputs/。缺输入时
    框架抛 EvidenceError 阻塞，本函数不提供任何兜底合成数据。
    返回 (数据集, 上游记录列表)；上游缺失时后者为空列表。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise InputSchemaError("036_input 顶层必须是对象")
    fp_raw = raw.get("failure_points", [])
    disp_raw = raw.get("dispositions", [])
    graph_raw = raw.get("dependency_graph", {})
    if not isinstance(fp_raw, (list, tuple)) or not fp_raw:
        raise InputSchemaError("failure_points 必须是非空列表")
    if not isinstance(disp_raw, (list, tuple)) or not disp_raw:
        raise InputSchemaError("dispositions 必须是非空列表")
    if not isinstance(graph_raw, dict):
        raise InputSchemaError("dependency_graph 必须是对象")

    failure_points: list[FailurePoint] = []
    for index, item in enumerate(fp_raw, 1):
        if not isinstance(item, dict):
            raise InputSchemaError(f"failure_points 第 {index} 条不是对象")
        fp = FailurePoint.from_dict(item)
        if not fp.id.strip():
            raise InputSchemaError(f"failure_points 第 {index} 条缺 id")
        failure_points.append(fp)

    dispositions: list[Disposition] = []
    for index, item in enumerate(disp_raw, 1):
        if not isinstance(item, dict):
            raise InputSchemaError(f"dispositions 第 {index} 条不是对象")
        disp = Disposition.from_dict(item)
        if not disp.failure_id.strip():
            raise InputSchemaError(f"dispositions 第 {index} 条缺 failure_id")
        dispositions.append(disp)

    nodes, edges = _coerce_graph(graph_raw)

    # 可选上游 035：存在则纳入交叉核对，缺失如实记录，绝不伪造。
    upstream_view = ctx.upstream(UPSTREAM_NUM, optional=True)
    upstream_available = upstream_view is not None
    upstream_records: list[dict[str, Any]] = []
    if upstream_view is not None:
        try:
            upstream_records = list(upstream_view.jsonl())
        except (MissingInputError, ValueError, OSError, TypeError):
            upstream_records = []

    data_origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    dataset = DesignRevisionDataset(
        project_title=str(raw.get("project_title", "")),
        from_version=str(raw.get("from_version", "v1")),
        to_version=str(raw.get("to_version", "v2")),
        reference_date=str(raw.get("reference_date", "")),
        failure_points=failure_points,
        dispositions=dispositions,
        nodes=nodes,
        edges=edges,
        synthetic=bool(raw.get("synthetic", False)),
        notice=str(raw.get("notice", "")),
        data_origin=data_origin,
        upstream_available=upstream_available,
        upstream_record_count=len(upstream_records),
        config={},
    )
    return dataset, upstream_records


# ---------------------------------------------------------------------------
# 9. 多格式渲染：Markdown 主产物 + 结构化 JSON + CSV + 变更 JSONL
# ---------------------------------------------------------------------------


def render_decision_matrix_rows(dataset: DesignRevisionDataset,
                                analysis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把每个失败点与其处置渲染成一行，供 CSV 输出。"""
    by_failure: dict[str, list[Disposition]] = {}
    for disp in dataset.dispositions:
        by_failure.setdefault(disp.failure_id, []).append(disp)
    issue_map: dict[str, list[str]] = {}
    for issue in list(analysis["consistency_issues"]) + list(analysis["metadata_issues"]):
        issue_map.setdefault(issue["failure_id"], []).append(issue["issue"])
    rows: list[dict[str, Any]] = []
    for fp in dataset.failure_points:
        disp_list = by_failure.get(fp.id, [])
        disp = disp_list[0] if disp_list else None
        state = disp.state if disp else ""
        rows.append({
            "failure_id": fp.id,
            "title": fp.title,
            "component": fp.component,
            "severity": fp.severity,
            "disposition_count": len(disp_list),
            "state": state,
            "state_label": STATE_LABELS.get(state, ""),
            "decision_by": disp.decision_by if disp else "",
            "decided_at": disp.decided_at if disp else "",
            "evidence_ref": disp.evidence_ref if disp else "",
            "risk_level": disp.risk_level if disp else "",
            "change_item_count": len(disp.changes) if disp else 0,
            "consistency_issue_count": len(issue_map.get(fp.id, [])),
            "covered": 1 if disp_list else 0,
        })
    return rows


def render_structured_json(dataset: DesignRevisionDataset,
                           analysis: Mapping[str, Any],
                           impact: ImpactAssessment,
                           version: VersionInfo) -> dict[str, Any]:
    """结构化 JSON：供下游步骤与人工复核读取的完整机器可读结果。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "dataset": dataset.to_dict(),
        "coverage": analysis["coverage"].to_dict(),
        "state_machine": dict(analysis["state_machine"]),
        "state_classification": dict(analysis["classification"]),
        "consistency_issues": list(analysis["consistency_issues"]),
        "metadata_issues": list(analysis["metadata_issues"]),
        "impact": impact.to_dict(),
        "version": version.to_dict(),
        "decision_valid": bool(analysis["valid"]),
    }


def render_impact_json(impact: ImpactAssessment) -> dict[str, Any]:
    """影响面专用 JSON，附算法口径说明。"""
    return {
        "algorithm": "有向依赖图 BFS 最短深度 + Kahn 拓扑排序 + DFS 三色环检测",
        "impact": impact.to_dict(),
        "note": "边方向表示变更影响的传播方向；深度为距最近变更源的最短边数",
    }


def render_verification_json(analysis: Mapping[str, Any],
                             impact: ImpactAssessment,
                             version: VersionInfo,
                             cross: Mapping[str, Any],
                             config: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：状态机、覆盖率、一致性、环检测、上游与配置如实汇总。"""
    return {
        "generated_at": io.utc_now_iso(),
        "state_machine": dict(analysis["state_machine"]),
        "state_classification": dict(analysis["classification"]),
        "coverage": analysis["coverage"].to_dict(),
        "consistency_issues": list(analysis["consistency_issues"]),
        "metadata_issues": list(analysis["metadata_issues"]),
        "cycle_detection": {
            "performed": impact.cycle_detection_performed,
            "has_cycle": impact.has_cycle,
            "cycles": impact.cycles,
            "topological_order_size": len(impact.topological_order),
        },
        "unmapped_targets": list(impact.unmapped_targets),
        "version": version.to_dict(),
        "upstream": dict(cross),
        "config": dict(config),
        "statement": "程序只做结构化登记、三态判定、覆盖率、影响面传播与可复算校验，"
                     "不代替研究者做设计决策，也不伪造上游产物",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果的 JSON 封装。"""
    return {
        "total": len(cases),
        "passed": sum(1 for case in cases if case["passed"]),
        "cases": list(cases),
    }


def render_markdown(dataset: DesignRevisionDataset,
                    analysis: Mapping[str, Any],
                    impact: ImpactAssessment,
                    version: VersionInfo,
                    change_log: Sequence[Mapping[str, Any]],
                    cross: Mapping[str, Any],
                    config: Mapping[str, Any],
                    reference: date,
                    checks: Sequence[Check]) -> str:
    """渲染主产物 036_design_v2.md。

    全部内容取自输入与真实计算结果；不生成研究结论，不补写未录入的
    设计内容，不把本地校验说成已查证。
    """
    coverage = analysis["coverage"]
    state = analysis["state_machine"]
    matrix = render_decision_matrix_rows(dataset, analysis)
    lines: list[str] = []

    lines.append("# 036 设计修订 · v2 设计与变更影响面记录")
    lines.append("")
    lines.append(f"> 项目：{dataset.project_title}")
    lines.append(f"> 版本：{dataset.from_version} → {dataset.to_version}")
    lines.append(f"> 参考日期：{reference.isoformat()}")
    lines.append(f"> 数据来源：{dataset.data_origin}")
    lines.append(f"> 上游 035 可用：{'是' if dataset.upstream_available else '否'}"
                 f"（记录 {dataset.upstream_record_count} 条）")
    lines.append(f"> 验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("本报告由程序依据输入材料结构化生成；失败点、处置决定、变更条目与"
                 "依赖图均来自 `036_input`。程序不代写研究结论、不把本地格式校验"
                 "说成已查证、不代替人工审批。")
    lines.append("")

    lines.append("## 1. 输入失败点清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["失败点 id", "标题", "关联组件", "来源", "严重度", "观察日期"],
        [[fp.id, fp.title, fp.component, fp.source, fp.severity, fp.observed_at]
         for fp in dataset.failure_points]))

    lines.append("## 2. 处置决策矩阵")
    lines.append("")
    lines.append("三态说明：已解决 = 缺陷已修复并留痕；接受风险 = 保留原设计但附"
                 "理由、证据引用与风险等级；变更设计 = 绑定具体变更条目与前后版本 diff。")
    lines.append("")
    lines.append(io.markdown_table(
        ["失败点", "标题", "处置数", "状态", "中文标签", "决策人", "日期",
         "证据引用", "风险等级", "变更条目数", "一致性问题数", "已覆盖"],
        [[row["failure_id"], row["title"], row["disposition_count"], row["state"],
          row["state_label"], row["decision_by"], row["decided_at"],
          row["evidence_ref"], row["risk_level"], row["change_item_count"],
          row["consistency_issue_count"], row["covered"]]
         for row in matrix]))

    lines.append("## 3. 三态状态机与处置覆盖率")
    lines.append("")
    lines.append(f"- 失败点总数：{coverage.total}")
    lines.append(f"- 已覆盖：{coverage.covered_count}")
    lines.append(f"- 处置覆盖率：{coverage.coverage_ratio:.6f}")
    lines.append(f"- 未覆盖失败点：{', '.join(coverage.uncovered) or '（无）'}")
    lines.append(f"- 缺失处置（0 个）：{', '.join(state['missing_ids']) or '（无）'}")
    lines.append(f"- 多重处置（>1 个）：{', '.join(state['multiple_ids']) or '（无）'}")
    lines.append(f"- 未知状态：{', '.join(state['unknown_states']) or '（无）'}")
    lines.append(f"- 孤立处置（指向不存在的失败点）：{', '.join(coverage.orphan) or '（无）'}")
    lines.append("")
    lines.append(io.markdown_table(
        ["状态", "中文标签", "处置数"],
        [[s, STATE_LABELS[s],
          sum(1 for d in dataset.dispositions if d.state == s)]
         for s in DISPOSITION_STATES]))

    lines.append("## 4. 决策一致性与元数据核验")
    lines.append("")
    issues = list(analysis["consistency_issues"]) + list(analysis["metadata_issues"])
    if issues:
        lines.append(io.markdown_table(
            ["失败点", "状态", "问题"],
            [[item["failure_id"], item["state"], item["issue"]] for item in issues]))
    else:
        lines.append("未发现处置类型与附带字段不匹配、或决策人/日期/证据引用缺失的问题。")
        lines.append("")

    lines.append("## 5. 变更条目与前后版本 diff")
    lines.append("")
    if not change_log:
        lines.append("本次输入未包含变更设计条目。")
        lines.append("")
    for record in change_log:
        lines.append(f"### 5.{record['seq']} {record['item_id']} · "
                     f"{record['kind_label']} · {record['target']}")
        lines.append("")
        lines.append(f"- 关联失败点：`{record['failure_id']}`")
        lines.append(f"- 版本：{record['before_version']} → {record['after_version']}")
        lines.append(f"- 决策人 / 日期 / 证据引用：`{record['decision_by']}` / "
                     f"`{record['decided_at']}` / `{record['evidence_ref']}`")
        lines.append(f"- 变更前：{record['before']}")
        lines.append(f"- 变更后：{record['after']}")
        lines.append(f"- 记录 SHA-256：`{record['record_sha256']}`")
        lines.append("")
        lines.append("```diff")
        lines.append(str(record["diff"]))
        lines.append("```")
        lines.append("")

    lines.append("## 6. 变更影响面传播评估")
    lines.append("")
    lines.append("依赖图为有向图，边方向表示「变更影响传播方向」。从每个变更条目的"
                 "target 节点出发做 BFS，得到受影响节点集合与最短深度；同时以"
                 "Kahn 拓扑排序与 DFS 三色标记做环检测。")
    lines.append("")
    lines.append(f"- 变更源节点（已映射）：{', '.join(impact.start_nodes) or '（无）'}")
    lines.append(f"- 未映射变更目标：{', '.join(impact.unmapped_targets) or '（无）'}")
    lines.append(f"- 可达节点数：{impact.reachable_count}")
    lines.append(f"- 受影响节点数（深度 > 0）：{len(impact.affected_nodes)}")
    lines.append(f"- 最大传播深度：{impact.max_depth}")
    lines.append(f"- 环检测已执行：{'是' if impact.cycle_detection_performed else '否'}；"
                 f"结果：{'发现环' if impact.has_cycle else '未发现环'}；"
                 f"拓扑序覆盖 {len(impact.topological_order)}/{len(dataset.nodes)} 个节点")
    lines.append("")
    lines.append(io.markdown_table(
        ["可达节点", "最短深度", "复核优先级"],
        [[node, impact.depths[node], impact.impact_scores.get(node, 0.0)]
         for node in sorted(impact.depths,
                            key=lambda x: (impact.depths[x], x))]))
    if impact.cycles:
        lines.append("环路径（显式记录，不静默忽略）：")
        lines.append("")
        for cycle in impact.cycles:
            lines.append("- " + " → ".join(cycle))
        lines.append("")
    lines.append("### 6.1 逐变更条目的影响闭包")
    lines.append("")
    lines.append(io.markdown_table(
        ["条目", "类型", "目标", "已映射", "受影响节点数", "该条目最大深度"],
        [[rec["item_id"], rec["kind_label"], rec["target"],
          "是" if rec["mapped"] else "否", len(rec["affected"]), rec["max_depth"]]
         for rec in impact.per_change]))

    lines.append("## 7. 版本指纹与变更日志")
    lines.append("")
    lines.append(f"- 基线指纹（{version.from_version}）：`{version.base_fingerprint}`")
    lines.append(f"- 结果指纹（{version.to_version}）：`{version.final_fingerprint}`")
    lines.append(f"- 变更条目数：{version.change_count}")
    lines.append(f"- 变更日志哈希链摘要：`{version.change_log_sha256}`")
    lines.append("")
    lines.append("变更日志逐条写入 `036_change_log.jsonl`，每条含前后版本 diff、"
                 "决策字段与 SHA-256 链指针，可逐条重算校验。")
    lines.append("")

    lines.append("## 8. 上游 035 与口径说明")
    lines.append("")
    lines.append(f"- 上游 035 交叉核对：{cross['note']}")
    lines.append(f"- 匹配失败点：{', '.join(cross['matched_ids']) or '（无）'}；"
                 f"未在上游出现的失败点：{', '.join(cross['unmatched_ids']) or '（无）'}")
    lines.append("- 三态处置（已解决 / 接受风险 / 变更设计）恰好其一；缺失或多重"
                 "均判不合格，未覆盖的失败点在覆盖率表中显式列出。")
    lines.append("- 「接受风险」须给出理由、证据引用与风险等级；「变更设计」须绑定"
                 "变量/指标/条件/流程条目并给出前后版本 diff。")
    lines.append("- 影响面由有向依赖图 BFS 计算，含环检测与拓扑序；环路径若存在"
                 "会显式列出，不静默忽略。")
    lines.append("- 自检模式使用明确标注 SYNTHETIC 的合成材料，产物不是科研结论。")
    lines.append("- 程序只能把设计决策登记为待人工复核的结构化记录，不代替研究者审批。")
    lines.append("")

    lines.append("## 9. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[check.name, "是" if check.passed else "否", check.detail, check.evidence]
         for check in checks]))

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 10. 内嵌确定性自测（不依赖外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；数值比较可带容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(fn: Any, exc_type: type[BaseException]) -> bool:
    """断言调用抛出指定异常类型。"""
    try:
        fn()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖全部关键函数与已知参考值。

    含编辑距离、正态 CDF、unified diff、图 BFS/拓扑/环检测、三态状态机、
    覆盖率、一致性、版本哈希链与 JSON 往返一致等已知参考值断言。
    本函数体所用示例数据均为局部构造，不来自外部文件、不写入产物。
    """
    cases: list[dict[str, Any]] = []
    cfg = {"min_rationale_chars": 8, "max_impact_depth": 12,
           "require_metadata": True, "reference_date_override": ""}

    # --- 规格与枚举 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MD))
    cases.append(_case("states_tuple", DISPOSITION_STATES,
                       ("resolved", "accepted_risk", "design_change")))
    cases.append(_case("state_label_resolved", STATE_LABELS["resolved"], "已解决"))
    cases.append(_case("state_label_risk", STATE_LABELS["accepted_risk"], "接受风险"))
    cases.append(_case("state_label_change", STATE_LABELS["design_change"], "变更设计"))
    cases.append(_case("change_kinds_tuple", CHANGE_KINDS,
                       ("variable", "metric", "condition", "process")))
    cases.append(_case("risk_levels_tuple", RISK_LEVELS,
                       ("low", "medium", "high", "critical")))

    # --- 文本规范化与编辑距离 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b \n c  "), "a b c"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ"), "abc"))
    cases.append(_case("normalize_token", normalize_token(" Var.Sample_Size "),
                       "var.sample.size"))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("normalized_similarity_both_empty",
                       normalized_similarity("", ""), 1.0))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))

    # --- 数值内核 ---
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5))
    cases.append(_case("normal_cdf_196", normal_cdf(1.96), 0.9750021,
                       tolerance=1e-6))
    cases.append(_case("normal_cdf_symmetry", normal_cdf(-1.96),
                       1.0 - normal_cdf(1.96), tolerance=1e-12))
    cases.append(_case("priority_score_medium_d0", priority_score("medium", 0),
                       round(normal_cdf(1.0), 6)))
    cases.append(_case("priority_score_decays",
                       priority_score("medium", 2) < priority_score("medium", 0),
                       True))
    cases.append(_case("risk_weight_critical", RISK_WEIGHT["critical"], 2.0))
    cases.append(_case("canonical_fingerprint_key_order",
                       canonical_fingerprint({"a": 1, "b": 2}),
                       canonical_fingerprint({"b": 2, "a": 1})))

    # --- 日期解析 ---
    cases.append(_case("date_iso", parse_date("2026-01-25").isoformat(),
                       "2026-01-25"))
    cases.append(_case("date_slash", parse_date("2026/1/5").isoformat(),
                       "2026-01-05"))
    cases.append(_case("date_cn", parse_date("2026年1月5日").isoformat(),
                       "2026-01-05"))
    cases.append(_case("date_year_month", parse_date("2026-03").isoformat(),
                       "2026-03-01"))
    cases.append(_case("date_year", parse_date("2025").isoformat(),
                       "2025-01-01"))
    cases.append(_case("date_datetime",
                       parse_date("2026-01-25T10:11:12Z").isoformat(),
                       "2026-01-25"))
    cases.append(_case("date_invalid_raises",
                       _expect_raises(lambda: parse_date("2026-02-30"),
                                      DecisionMetadataError), True))
    cases.append(_case("date_empty_raises",
                       _expect_raises(lambda: parse_date(""),
                                      DecisionMetadataError), True))

    # --- 逐行 diff ---
    cases.append(_case("unified_diff_simple",
                       unified_diff("a\nb\nc", "a\nx\nc"),
                       "  a\n- b\n+ x\n  c"))
    cases.append(_case("unified_diff_no_change",
                       unified_diff("a\nb", "a\nb"), "  a\n  b"))
    stats = diff_stats("a\nb", "a\nx")
    cases.append(_case("diff_stats_added", stats["added"], 1))
    cases.append(_case("diff_stats_removed", stats["removed"], 1))
    cases.append(_case("diff_stats_unchanged", stats["unchanged"], 1))

    # --- 图算法 ---
    chain_nodes = ["A", "B", "C", "D"]
    chain_edges = [("A", "B"), ("B", "C"), ("C", "D")]
    chain_adj = build_adjacency(chain_nodes, chain_edges)
    cases.append(_case("build_adjacency_count", len(chain_adj), 4))
    cases.append(_case("build_adjacency_sorted", chain_adj["A"], ["B"]))
    cases.append(_case("build_adjacency_bad_edge",
                       _expect_raises(
                           lambda: build_adjacency(["A"], [("A", "Z")]),
                           DependencyGraphError), True))
    cases.append(_case("bfs_depths_chain",
                       bfs_depths(chain_adj, ["A"]),
                       {"A": 0, "B": 1, "C": 2, "D": 3}))
    cases.append(_case("bfs_depths_multi_start",
                       bfs_depths(chain_adj, ["A", "C"]),
                       {"A": 0, "B": 1, "C": 0, "D": 1}))
    cases.append(_case("bfs_depths_unknown_start",
                       bfs_depths(chain_adj, ["Z"]), {}))
    cases.append(_case("reverse_adjacency", reverse_adjacency(chain_adj)["D"],
                       ["C"]))
    cases.append(_case("detect_cycles_acyclic", detect_cycles(chain_adj), []))
    cyc_adj = build_adjacency(["A", "B", "C", "D"],
                              [("A", "B"), ("B", "C"), ("C", "A")])
    cycles = detect_cycles(cyc_adj)
    cases.append(_case("detect_cycles_count", len(cycles), 1))
    cases.append(_case("detect_cycles_nodes",
                       sorted(cycles[0][:-1]) if cycles else [],
                       ["A", "B", "C"]))
    order_acyclic, has_cycle_acyclic = topological_order(chain_adj)
    cases.append(_case("topological_order_acyclic", has_cycle_acyclic, False))
    cases.append(_case("topological_order_length", len(order_acyclic), 4))
    _, has_cycle_cyclic = topological_order(cyc_adj)
    cases.append(_case("topological_order_cyclic", has_cycle_cyclic, True))

    # --- 数据模型构造（局部示例，不写入产物） ---
    fp1 = FailurePoint(id="F1", title="样本量不足",
                       component="var.sample_size", source="pilot",
                       severity="high", observed_at="2026-01-12",
                       description="预实验规模不足")
    fp2 = FailurePoint(id="F2", title="读数漂移",
                       component="metric.primary_endpoint", source="pilot",
                       severity="medium", observed_at="2026-01-14",
                       description="终点读数出现漂移")
    ch1 = ChangeItem(item_id="C1", kind="variable", target="var.x",
                     before="x=1", after="x=2", before_version="v1",
                     after_version="v2", rationale="调整取值")
    ch2 = ChangeItem(item_id="C2", kind="metric", target="metric.y",
                     before="y=8w", after="y=12w", before_version="v1",
                     after_version="v2", rationale="对齐时点")
    d_resolved = Disposition(failure_id="F1", state="resolved",
                             decision_by="负责人", decided_at="2026-01-25",
                             evidence_ref="EV-1", rationale="已完成重算并更新草稿",
                             resolution_note="更新样本量参数")
    d_risk = Disposition(failure_id="F2", state="accepted_risk",
                         decision_by="负责人", decided_at="2026-01-25",
                         evidence_ref="EV-2", rationale="漂移在可容忍范围内，保留口径",
                         risk_level="medium")
    d_change = Disposition(failure_id="F3", state="design_change",
                           decision_by="负责人", decided_at="2026-01-26",
                           evidence_ref="EV-3", rationale="变更设计条目",
                           changes=[ch1, ch2])
    cases.append(_case("failure_point_roundtrip",
                       FailurePoint.from_dict(fp1.to_dict()).to_dict(),
                       fp1.to_dict()))
    cases.append(_case("change_item_roundtrip",
                       ChangeItem.from_dict(ch1.to_dict()).to_dict(),
                       ch1.to_dict()))
    cases.append(_case("change_item_is_real", ch1.is_real_change, True))
    cases.append(_case("disposition_roundtrip",
                       Disposition.from_dict(d_change.to_dict()).to_dict(),
                       d_change.to_dict()))
    cases.append(_case("disposition_state_label", d_risk.state_label, "接受风险"))

    # --- 三态状态机与覆盖率 ---
    cls_ok = classify_disposition_states([d_resolved, d_risk])
    cases.append(_case("classify_states", cls_ok,
                       {"F1": ["resolved"], "F2": ["accepted_risk"]}))
    sm_ok = evaluate_state_machine(["F1", "F2"], cls_ok)
    cases.append(_case("state_machine_exactly_one", sm_ok["exactly_one_count"], 2))
    cases.append(_case("state_machine_no_missing", sm_ok["missing_ids"], []))
    sm_missing = evaluate_state_machine(["F1", "F2", "F3"], cls_ok)
    cases.append(_case("state_machine_missing_detected",
                       sm_missing["missing_ids"], ["F3"]))
    sm_multiple = evaluate_state_machine(
        ["F1"], {"F1": ["resolved", "resolved"]})
    cases.append(_case("state_machine_multiple_detected",
                       sm_multiple["multiple_ids"], ["F1"]))
    sm_unknown = evaluate_state_machine(["F1"], {"F1": ["unknown_state"]})
    cases.append(_case("state_machine_unknown_detected",
                       sm_unknown["unknown_states"], ["unknown_state"]))
    cases.append(_case("require_state_machine_raises",
                       _expect_raises(
                           lambda: require_valid_state_machine(sm_multiple),
                           DispositionStateError), True))
    cov_full = compute_coverage(["F1", "F2"], ["F1", "F2"])
    cases.append(_case("coverage_full_ratio", cov_full.coverage_ratio, 1.0))
    cases.append(_case("coverage_full_uncovered", cov_full.uncovered, []))
    cov_gap = compute_coverage(["F1", "F9"], ["F1"])
    cases.append(_case("coverage_gap_uncovered_explicit",
                       cov_gap.uncovered, ["F9"]))
    cases.append(_case("coverage_gap_ratio", cov_gap.coverage_ratio, 0.5))
    cov_orphan = compute_coverage(["F1"], ["F1", "FX"])
    cases.append(_case("coverage_orphan_explicit", cov_orphan.orphan, ["FX"]))
    cases.append(_case("coverage_roundtrip",
                       CoverageReport.from_dict(cov_gap.to_dict()).to_dict(),
                       cov_gap.to_dict()))
    cases.append(_case("require_coverage_raises",
                       _expect_raises(lambda: require_coverage_complete(cov_gap),
                                      CoverageError), True))

    # --- 决策一致性 / 元数据 ---
    cases.append(_case("consistency_resolved_ok",
                       validate_consistency(d_resolved, cfg), []))
    cases.append(_case("consistency_risk_ok",
                       validate_consistency(d_risk, cfg), []))
    cases.append(_case("consistency_change_ok",
                       validate_consistency(d_change, cfg), []))
    d_risk_bad = Disposition(failure_id="F2", state="accepted_risk",
                             decision_by="负责人", decided_at="2026-01-25",
                             evidence_ref="EV-2", rationale="理由充分说明文字",
                             risk_level="")
    cases.append(_case("accepted_risk_missing_risk_level",
                       "accepted_risk_invalid_risk_level"
                       in validate_accepted_risk(d_risk_bad, cfg), True))
    cases.append(_case("require_accepted_risk_raises",
                       _expect_raises(
                           lambda: require_accepted_risk_complete(d_risk_bad, cfg),
                           DecisionMetadataError), True))
    d_change_empty = Disposition(failure_id="F3", state="design_change",
                                 decision_by="负责人", decided_at="2026-01-26",
                                 evidence_ref="EV-3", rationale="变更设计")
    cases.append(_case("design_change_no_items",
                       validate_design_change(d_change_empty, cfg),
                       ["design_change_missing_change_items"]))
    ch_same = ChangeItem(item_id="C9", kind="variable", target="var.x",
                         before="x=1", after="x=1", before_version="v1",
                         after_version="v2", rationale="无差异")
    d_change_same = Disposition(failure_id="F3", state="design_change",
                                decision_by="负责人", decided_at="2026-01-26",
                                evidence_ref="EV-3", rationale="变更设计",
                                changes=[ch_same])
    cases.append(_case("design_change_no_real_diff",
                       any("no_before_after_diff" in x
                           for x in validate_design_change(d_change_same, cfg)),
                       True))
    cases.append(_case("require_design_change_raises",
                       _expect_raises(
                           lambda: require_design_change_complete(
                               d_change_empty, cfg),
                           DesignChangeError), True))
    cases.append(_case("metadata_ok", validate_metadata(d_resolved, cfg), []))
    d_meta_bad = Disposition(failure_id="F1", state="resolved",
                             decision_by="", decided_at="2026-01-25",
                             evidence_ref="EV-1", rationale="说明文字足够长")
    cases.append(_case("metadata_missing_decision_by",
                       "missing_decision_by" in validate_metadata(d_meta_bad, cfg),
                       True))
    cases.append(_case("require_metadata_raises",
                       _expect_raises(
                           lambda: require_metadata_complete(d_meta_bad, cfg),
                           DecisionMetadataError), True))
    d_resolved_with_risk = Disposition(
        failure_id="F1", state="resolved", decision_by="负责人",
        decided_at="2026-01-25", evidence_ref="EV-1",
        rationale="说明文字足够长", risk_level="high")
    cases.append(_case("consistency_resolved_carries_risk",
                       "resolved_must_not_carry_risk_level"
                       in validate_consistency(d_resolved_with_risk, cfg), True))

    # --- 影响面评估 ---
    impact_nodes = ["var.x", "metric.y", "stage.a", "stage.b", "stage.c"]
    impact_edges = [("var.x", "stage.a"), ("stage.a", "stage.b"),
                    ("stage.b", "stage.c"), ("metric.y", "stage.b")]
    impact_adj = build_adjacency(impact_nodes, impact_edges)
    ch_single = ChangeItem(item_id="C1", kind="variable", target="var.x",
                           before="x=1", after="x=2", before_version="v1",
                           after_version="v2", rationale="调整取值")
    d_single = Disposition(failure_id="F3", state="design_change",
                           decision_by="负责人", decided_at="2026-01-26",
                           evidence_ref="EV-3", rationale="变更设计",
                           changes=[ch_single])
    impact = assess_impact([d_single], impact_adj, cfg)
    cases.append(_case("impact_unmapped_empty", impact.unmapped_targets, []))
    cases.append(_case("impact_max_depth", impact.max_depth, 3))
    cases.append(_case("impact_no_cycle", impact.has_cycle, False))
    cases.append(_case("impact_cycle_detection_performed",
                       impact.cycle_detection_performed, True))
    cases.append(_case("impact_affected_nonempty",
                       len(impact.affected_nodes) > 0, True))
    cases.append(_case("impact_depths_match_bfs",
                       impact.depths, bfs_depths(impact_adj, impact.start_nodes)))
    cases.append(_case("impact_per_change_count", len(impact.per_change), 1))
    cases.append(_case("impact_roundtrip",
                       ImpactAssessment.from_dict(impact.to_dict()).to_dict(),
                       impact.to_dict()))
    unmapped_ch = ChangeItem(item_id="C7", kind="process", target="proc.unknown",
                             before="a", after="b", before_version="v1",
                             after_version="v2", rationale="目标缺失")
    d_unmapped = Disposition(failure_id="F3", state="design_change",
                             decision_by="负责人", decided_at="2026-01-26",
                             evidence_ref="EV-3", rationale="变更设计",
                             changes=[unmapped_ch])
    cases.append(_case("impact_unmapped_listed",
                       assess_impact([d_unmapped], impact_adj, cfg).unmapped_targets,
                       ["proc.unknown"]))
    cyclic_impact = assess_impact([d_single], cyc_adj, cfg)
    cases.append(_case("impact_cycle_detected_on_cyclic_graph",
                       cyclic_impact.has_cycle, True))
    cases.append(_case("impact_cycles_listed_on_cyclic_graph",
                       len(cyclic_impact.cycles) > 0, True))

    # --- 版本指纹与变更日志哈希链 ---
    ds = DesignRevisionDataset(
        project_title="自检", from_version="v1", to_version="v2",
        reference_date="2026-02-01", failure_points=[fp1, fp2],
        dispositions=[d_resolved, d_risk, d_change],
        nodes=impact_nodes, edges=impact_edges,
        synthetic=True, notice=SELFTEST_NOTICE,
        data_origin="SYNTHETIC_SELFTEST")
    base = compute_fingerprint(ds)
    log = build_change_log([d_resolved, d_risk, d_change], base, "v1", "v2")
    cases.append(_case("fingerprint_stable", compute_fingerprint(ds), base))
    ds_changed = DesignRevisionDataset.from_dict(ds.to_dict())
    ds_changed.project_title = "自检-变动"
    cases.append(_case("fingerprint_changes_on_payload_change",
                       compute_fingerprint(ds_changed) != base, True))
    cases.append(_case("change_log_count", len(log), 2))
    cases.append(_case("change_log_diff_present",
                       bool(log[0]["diff"].strip()), True))
    cases.append(_case("change_log_hash_chain_link",
                       log[1]["prev_record_sha256"], log[0]["record_sha256"]))
    cases.append(_case("change_log_chain_verify",
                       verify_change_log_chain(log, base), True))
    cases.append(_case("change_log_chain_broken_detected",
                       verify_change_log_chain(log, "wrong-base"), False))
    version = build_version_info(ds, log, base)
    cases.append(_case("version_change_count", version.change_count, 2))
    cases.append(_case("version_final_fingerprint", version.final_fingerprint,
                       log[-1]["record_sha256"]))
    cases.append(_case("version_roundtrip",
                       VersionInfo.from_dict(version.to_dict()).to_dict(),
                       version.to_dict()))
    cases.append(_case("dataset_roundtrip",
                       DesignRevisionDataset.from_dict(ds.to_dict()).to_dict(),
                       ds.to_dict()))

    # --- 上游交叉核对（缺失如实记录） ---
    cross_missing = cross_check_upstream([fp1, fp2], [])
    cases.append(_case("upstream_missing_available", cross_missing["available"],
                       False))
    cases.append(_case("upstream_missing_count", cross_missing["upstream_count"], 0))
    cross_present = cross_check_upstream(
        [fp1, fp2], [{"failure_id": "F1"}, {"failure_id": "FX"}])
    cases.append(_case("upstream_present_available", cross_present["available"],
                       True))
    cases.append(_case("upstream_matched_ids", cross_present["matched_ids"],
                       ["F1"]))
    cases.append(_case("upstream_unmatched_ids", cross_present["unmatched_ids"],
                       ["F2"]))

    # --- 汇总分析 ---
    analysis = analyze_dispositions([fp1, fp2], [d_resolved, d_risk], cfg)
    cases.append(_case("analysis_valid", analysis["valid"], True))
    cases.append(_case("analysis_exactly_one", analysis["exactly_one_count"], 2))
    cases.append(_case("analysis_no_consistency_issues",
                       analysis["consistency_issues"], []))
    cases.append(_case("analysis_no_metadata_issues",
                       analysis["metadata_issues"], []))

    # --- 渲染函数结构 ---
    matrix_rows = render_decision_matrix_rows(ds, analysis)
    cases.append(_case("matrix_row_count", len(matrix_rows),
                       len(ds.failure_points)))
    payload = render_structured_json(ds, analysis, impact, version)
    cases.append(_case("structured_payload_has_dataset",
                       "dataset" in payload, True))
    cases.append(_case("structured_payload_step", payload["step"], STEP_NUM))
    report = render_markdown(ds, analysis, impact, version, log,
                             cross_missing, cfg, parse_date("2026-02-01"), [])
    cases.append(_case("markdown_contains_project", ds.project_title in report,
                       True))
    cases.append(_case("markdown_contains_uncovered_label",
                       "未覆盖失败点" in report, True))
    cases.append(_case("markdown_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("self_test_payload_total",
                       render_self_test_payload([{"passed": True}])["total"], 1))

    return cases


# ---------------------------------------------------------------------------
# 11. Step036：装载 -> 真实计算 -> 写产物 -> 验收
# ---------------------------------------------------------------------------


class Step036(Step):
    """036 design_revision：真实的三态处置状态机、影响面传播与版本记录。

    requires_human=True：设计决策由输入材料中的 decision_by / decided_at /
    evidence_ref 登记，程序只做结构化、可复算校验，不代替研究者审批，
    也不伪造上游 035 产物。
    """

    SPEC_NUM = 36
    requires_human = True
    description = ("按失败点生成 v2 设计记录：三态处置状态机、覆盖率、"
                   "决策一致性、依赖图影响面传播、版本指纹与变更日志")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: DesignRevisionDataset | None = None
        self.upstream_records: list[dict[str, Any]] = []
        self.adjacency: dict[str, list[str]] = {}
        self.reference: date | None = None
        self.analysis: dict[str, Any] = {}
        self.impact: ImpactAssessment | None = None
        self.version: VersionInfo | None = None
        self.change_log: list[dict[str, Any]] = []
        self.upstream_cross: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        """装载输入并构造依赖图邻接表。"""
        self.dataset, self.upstream_records = load_036_input(self.ctx)
        assert self.dataset is not None
        self.adjacency = build_adjacency(self.dataset.nodes, self.dataset.edges)
        self.reference = reference_date_of(self.dataset, self.config)

    def _analyze(self) -> None:
        """执行全部真实计算：状态机、覆盖率、影响面、版本与上游核对。"""
        assert self.dataset is not None
        assert self.impact is None
        self.analysis = analyze_dispositions(
            self.dataset.failure_points, self.dataset.dispositions, self.config)
        self.impact = assess_impact(
            self.dataset.dispositions, self.adjacency, self.config)
        base = compute_fingerprint(self.dataset)
        self.change_log = build_change_log(
            self.dataset.dispositions, base,
            self.dataset.from_version, self.dataset.to_version)
        self.version = build_version_info(self.dataset, self.change_log, base)
        self.upstream_cross = cross_check_upstream(
            self.dataset.failure_points, self.upstream_records)

    def _write(self) -> list[Any]:
        """写出主产物与全部结构化产物，返回已写文件列表。"""
        assert self.dataset is not None
        assert self.impact is not None
        assert self.version is not None
        assert self.reference is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(
            ARTIFACT_DECISIONS,
            render_structured_json(self.dataset, self.analysis,
                                   self.impact, self.version)))
        written.append(store.write_csv(
            ARTIFACT_MATRIX,
            render_decision_matrix_rows(self.dataset, self.analysis),
            fieldnames=MATRIX_FIELDS))
        written.append(store.write_jsonl(ARTIFACT_CHANGE_LOG, self.change_log))
        written.append(store.write_json(
            ARTIFACT_IMPACT, render_impact_json(self.impact)))
        written.append(store.write_json(ARTIFACT_VERSION, self.version.to_dict()))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_json(self.analysis, self.impact, self.version,
                                     self.upstream_cross, self.config)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 两遍渲染：第一遍用不含报告文本的断言生成报告，第二遍基于已生成
        # 报告重算断言并覆写，使报告内展示的断言状态与实际最终状态一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            self.dataset, self.analysis, self.impact, self.version,
            self.change_log, self.upstream_cross, self.config,
            self.reference, preview_checks)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            self.dataset, self.analysis, self.impact, self.version,
            self.change_log, self.upstream_cross, self.config,
            self.reference, final_checks)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        """执行本步：装载 -> 计算 -> 写产物 -> 返回结果。"""
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       optional_upstream=UPSTREAM_NUM)
        self._load()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        assert self.impact is not None
        assert self.version is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "failure_point_count": len(self.dataset.failure_points),
                "disposition_count": len(self.dataset.dispositions),
                "state_counts": {
                    state: sum(1 for d in self.dataset.dispositions
                               if d.state == state)
                    for state in DISPOSITION_STATES
                },
                "exactly_one_count": self.analysis["exactly_one_count"],
                "coverage_ratio": self.analysis["coverage"].coverage_ratio,
                "uncovered_count": len(self.analysis["coverage"].uncovered),
                "orphan_count": len(self.analysis["coverage"].orphan),
                "consistency_issue_count": len(self.analysis["consistency_issues"]),
                "metadata_issue_count": len(self.analysis["metadata_issues"]),
                "decision_valid": self.analysis["valid"],
                "change_item_count": len(self.change_log),
                "impact_reachable_count": self.impact.reachable_count,
                "impact_affected_count": len(self.impact.affected_nodes),
                "impact_max_depth": self.impact.max_depth,
                "impact_has_cycle": self.impact.has_cycle,
                "impact_cycle_count": len(self.impact.cycles),
                "unmapped_target_count": len(self.impact.unmapped_targets),
                "version_from": self.version.from_version,
                "version_to": self.version.to_version,
                "base_fingerprint": self.version.base_fingerprint,
                "final_fingerprint": self.version.final_fingerprint,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_035_available": self.dataset.upstream_available,
                "upstream_035_record_count": self.dataset.upstream_record_count,
                "data_origin": self.dataset.data_origin,
            },
            note="三态处置状态机、覆盖率、影响面传播与版本指纹均基于输入真实复算；"
                 "程序不代写设计决策，不伪造上游产物",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把验收标准逐条转成基于产物内容与真实复算的断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        assert self.impact is not None
        assert self.version is not None
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        analysis = self.analysis
        coverage = analysis["coverage"]
        state = analysis["state_machine"]
        fids = analysis["failure_ids"]
        impact = self.impact
        version = self.version
        dispositions = dataset.dispositions

        def _date_ok(disp: Disposition) -> bool:
            try:
                parse_date(disp.decided_at)
            except DecisionMetadataError:
                return False
            return True

        all_states = [s for states in analysis["classification"].values()
                      for s in states]
        accepted = [d for d in dispositions if d.state == "accepted_risk"]
        changed = [d for d in dispositions if d.state == "design_change"]
        all_changes = [c for d in changed for c in d.changes]
        kinds_present = {c.kind for c in all_changes}
        chain_ok = verify_change_log_chain(self.change_log,
                                           version.base_fingerprint)
        csv_rows = (io.read_csv(self.store.resolve(ARTIFACT_MATRIX))
                    if self.store.exists(ARTIFACT_MATRIX) else [])
        log_rows = (io.read_jsonl(self.store.resolve(ARTIFACT_CHANGE_LOG))
                    if self.store.exists(ARTIFACT_CHANGE_LOG) else [])
        decisions_payload = (self.store.read_json(ARTIFACT_DECISIONS)
                             if self.store.exists(ARTIFACT_DECISIONS) else {})
        roundtrip_ok = bool(decisions_payload) and (
            DesignRevisionDataset.from_dict(
                decisions_payload.get("dataset", {})).to_dict()
            == dataset.to_dict())

        checks.append(Check(
            "all_failure_points_have_exactly_one_state",
            state["exactly_one_count"] == len(fids)
            and not state["missing_ids"]
            and not state["multiple_ids"]
            and not state["unknown_states"],
            f"恰好一个合法处置 {state['exactly_one_count']}/{len(fids)}；"
            f"缺失 {len(state['missing_ids'])}，多重 {len(state['multiple_ids'])}，"
            f"未知状态 {len(state['unknown_states'])}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "no_uncovered_failure_points",
            not coverage.uncovered,
            f"未覆盖失败点 {coverage.uncovered}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "coverage_ratio_is_complete",
            abs(coverage.coverage_ratio - 1.0) < 1e-9,
            f"处置覆盖率 {coverage.coverage_ratio:.6f}",
            ARTIFACT_DECISIONS))
        checks.append(Check(
            "no_orphan_dispositions",
            not coverage.orphan,
            f"孤立处置 {coverage.orphan}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "all_disposition_states_in_enum",
            bool(all_states) and all(s in DISPOSITION_STATES for s in all_states),
            f"状态枚举核对 {len(all_states)} 项",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "accepted_risk_fields_complete",
            bool(accepted) and all(
                not validate_accepted_risk(d, self.config) for d in accepted),
            f"接受风险处置 {len(accepted)} 条均含理由/证据引用/风险等级",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "design_change_items_bound",
            bool(changed) and all(
                not validate_design_change(d, self.config) for d in changed),
            f"变更设计处置 {len(changed)} 条均绑定合法变更条目",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "design_change_before_after_diff",
            bool(all_changes) and all(
                c.is_real_change and unified_diff(c.before, c.after).strip()
                for c in all_changes),
            f"{len(all_changes)} 条变更均有前后差异与逐行 diff",
            ARTIFACT_CHANGE_LOG))
        checks.append(Check(
            "change_kinds_are_valid",
            bool(kinds_present) and kinds_present.issubset(set(CHANGE_KINDS)),
            f"变更类别集合 {sorted(kinds_present)}",
            ARTIFACT_CHANGE_LOG))
        checks.append(Check(
            "decision_metadata_complete",
            all(not validate_metadata(d, self.config) for d in dispositions),
            f"{len(dispositions)} 条处置的决策人/日期/证据引用校验",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "all_decision_dates_parseable",
            all(_date_ok(d) for d in dispositions),
            "全部决策日期可由本地解析器还原为合法日历日期",
            ARTIFACT_DECISIONS))
        checks.append(Check(
            "decision_consistency_no_issues",
            not analysis["consistency_issues"],
            f"一致性问题 {len(analysis['consistency_issues'])} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "decision_metadata_no_issues",
            not analysis["metadata_issues"],
            f"元数据问题 {len(analysis['metadata_issues'])} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "impact_bfs_depths_recompute",
            bfs_depths(self.adjacency, impact.start_nodes) == impact.depths,
            "影响面 BFS 深度可复算一致",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "impact_affected_nonempty",
            len(impact.affected_nodes) > 0,
            f"受影响节点 {len(impact.affected_nodes)} 个",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "impact_max_depth_bounded",
            impact.max_depth <= int(self.config["max_impact_depth"]),
            f"最大传播深度 {impact.max_depth} ≤ "
            f"配置上限 {self.config['max_impact_depth']}",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "cycle_detection_performed_and_consistent",
            impact.cycle_detection_performed
            and (impact.has_cycle == bool(impact.cycles)),
            f"环检测已执行；has_cycle={impact.has_cycle}，"
            f"环路径数={len(impact.cycles)}",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "topological_order_covers_acyclic_graph",
            (impact.has_cycle or
             len(impact.topological_order) == len(dataset.nodes)),
            f"拓扑序覆盖 {len(impact.topological_order)}/{len(dataset.nodes)} 节点",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "change_targets_all_mapped",
            not impact.unmapped_targets,
            f"未映射变更目标 {impact.unmapped_targets}",
            ARTIFACT_IMPACT))
        checks.append(Check(
            "version_fingerprint_recompute",
            compute_fingerprint(dataset) == version.base_fingerprint,
            "v1 基线指纹可由当前设计状态重算一致",
            ARTIFACT_VERSION))
        checks.append(Check(
            "change_log_hash_chain_valid",
            chain_ok,
            f"变更日志 {len(self.change_log)} 条哈希链逐条复核",
            ARTIFACT_CHANGE_LOG))
        checks.append(Check(
            "change_log_jsonl_readback",
            len(log_rows) == len(self.change_log),
            f"JSONL 读回 {len(log_rows)} 条，应等于 {len(self.change_log)}",
            ARTIFACT_CHANGE_LOG))
        checks.append(Check(
            "decision_matrix_csv_row_count",
            len(csv_rows) == len(fids),
            f"CSV 行数 {len(csv_rows)} 应等于失败点数 {len(fids)}",
            ARTIFACT_MATRIX))
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 中的数据集可完整往返还原",
            ARTIFACT_DECISIONS))
        checks.append(Check(
            "markdown_contains_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "主产物回写原始验收标准，便于人工复核",
            ARTIFACT_MD))
        checks.append(Check(
            "markdown_declares_data_origin",
            bool(report_text) and dataset.data_origin in report_text,
            f"主产物声明数据来源 {dataset.data_origin}",
            ARTIFACT_MD))
        checks.append(Check(
            "markdown_lists_uncovered_failure_points",
            bool(report_text) and "未覆盖失败点" in report_text,
            "主产物显式列出未覆盖失败点栏目",
            ARTIFACT_MD))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "upstream_availability_recorded_honestly",
            self.upstream_cross.get("available", None)
            == dataset.upstream_available,
            f"上游 035 可用性与交叉核对记录一致："
            f"{dataset.upstream_available}",
            ARTIFACT_VERIFICATION))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step036


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 036 design_revision：三态处置状态机与变更影响面评估")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    parser.add_argument("--strict", action="store_true",
                        help="自测失败时抛异常而非仅返回非零退出码")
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
        if failed and args.strict:
            raise SelfTestFailure(
                f"{len(failed)} 个内嵌自测未通过："
                + ", ".join(c["name"] for c in failed[:5]))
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
