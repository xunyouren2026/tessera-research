# -*- coding: utf-8 -*-
"""步骤 031/100 · annotation_protocol_v1（标注协议 v1 设计）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 设计标注规范与歧义处理
    输入  : 028/029
    输出  : 标注手册 v1
    产物  : outputs/031_annotation_v1.md
    验收  : 每个标签有定义+正例+反例+边界规则；歧义处理流程成文

本模块做的是一件真实、有限、可验证的软件工作：**把研究者录入的一份
标注协议草稿（标签 schema、正例、反例、边界规则、歧义引导、标签间互斥/
层级关系、示例来源定位、歧义处理流程）变成带完整性校验、带正例/反例
冲突检测、带边界覆盖率统计、带歧义状态机、带冲突图、带协议指纹与版本号、
带可追溯记录、带多格式渲染的结构化产物**。

它明确不做、也绝不伪装做的事：
    * 不代替研究者设计/撰写标注规则内容；标签定义、示例文本、边界规则、
      歧义流程字段必须来自 ``selftest_inputs/031_input.json``（真实模式为
      ``inputs/031_input.json``），缺输入即由框架阻塞，绝不填假数据。
    * 不把"格式通过"说成"标注质量已达标"，只做结构完整性校验并如实呈现。
    * 不把自检合成数据冒充真实材料：产物携带 data_origin 与数据血缘标记。
    * 歧义状态机只把"触发条件→裁决人→裁决依据→归档"流程成文并做一次
      程序化流转验证（终态拒动作），不假装程序能替裁决人作出实质裁决。
    * 不把本地结构校验说成已查证外部事实。

模块自包含：除执行框架 ``research_agent.core`` / ``research_agent.io`` /
``research_agent.spec`` 外不依赖第三方包；文本规范化、编辑距离、Jaro-
Winkler、分位数、并查集、环检测、SHA-256 指纹、版本比较、状态机、冲突图、
渲染与自测全部在本文件内真实实现，可直接单跑：

    python 031_annotation_protocol_v1/s031_annotation_protocol_v1.py --self-test
    python 031_annotation_protocol_v1/s031_annotation_protocol_v1.py --selftest
    python -m research_agent run 031 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（031_annotation_protocol_v1/），不是 Python 包。
# 加入项目根，使独立运行时仍能导入 research_agent 框架。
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
# 0. 常量、方法学默认参数与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 31
SLUG = "annotation_protocol_v1"

# 主产物名严格等于 spec_of(31).artifact_rel（在 self_test 中断言一致）。
ARTIFACT_MD = "031_annotation_v1.md"
ARTIFACT_JSON = "031_protocol_v1.json"
ARTIFACT_TAGS_CSV = "031_tags.csv"
ARTIFACT_EXAMPLES_CSV = "031_examples.csv"
ARTIFACT_RELATIONS_JSONL = "031_relations.jsonl"
ARTIFACT_CONFLICTS_JSON = "031_conflicts.json"
ARTIFACT_BOUNDARY_JSON = "031_boundary_coverage.json"
ARTIFACT_AMBIGUITY_JSON = "031_ambiguity_cases.json"
ARTIFACT_PROVENANCE_JSON = "031_provenance.json"
ARTIFACT_VERIFICATION = "031_verification.json"
ARTIFACT_SELFTEST = "031_self_test.json"

INPUT_NAME = "031_input"
UPSTREAM_NUMS = (28, 29)
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 标签 schema 的必备字段。四要素是验收标准硬要求，缺任一即判不合格。
REQUIRED_TAG_FIELDS = (
    "id", "name", "definition", "positive_examples", "negative_examples",
    "boundary_rules", "ambiguity_guide", "version",
)
FOUR_ELEMENTS = ("definition", "positive_examples", "negative_examples",
                 "boundary_rules")

# 边界规则可声明覆盖的类别枚举（可被 config 覆盖为枚举集合）。
BOUNDARY_CATEGORIES = ("scope", "overlap", "exception", "temporal")

# 歧义处理流程状态机：合法状态转换图。终态 archived 无任何出边，
# 因此到达终态后任何进一步动作都被拒绝（"终态拒动作"）。
AMBIGUITY_TRANSITIONS: dict[str, frozenset[str]] = {
    "detected": frozenset({"clarifying"}),
    "clarifying": frozenset({"adjudicating", "detected"}),
    "adjudicating": frozenset({"archived", "clarifying"}),
    "archived": frozenset(),
}
TERMINAL_REJECT_TOKEN = "terminal_state_rejects_action"

SEVERITY_ORDER = ("info", "warning", "error")

# 方法学默认参数：允许被 ctx.config_value() 覆盖。
CONFIG_DEFAULTS: dict[str, Any] = {
    "min_definition_chars": 10,
    "min_positive_examples": 1,
    "min_negative_examples": 1,
    "min_boundary_rules": 1,
    "boundary_categories": BOUNDARY_CATEGORIES,
    "near_duplicate_threshold": 0.92,
    "enable_near_duplicate_warning": True,
    "strict_version": True,
    "ambiguity_min_triggers": 1,
    "ambiguity_min_basis": 1,
    "provenance_key_length": 16,
}

TAG_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.\-]{0,31}$")
TAG_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\- ]{1,63}$")
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
LOCATOR_RE = re.compile(r"^[A-Za-z0-9_.\-]+:(?:p\.\d+|L\d+|s\d+|para\d+)$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RANGE = re.compile(r"[\u4e00-\u9fff]")
WHITESPACE_RE = re.compile(r"\s+", re.UNICODE)
VERSION_PART = frozenset({"major", "minor", "patch"})


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分输入不合规与程序错误）
# ---------------------------------------------------------------------------


class ProtocolSchemaError(ValueError):
    """标注协议整体结构不满足 schema 或验收标准，属输入不合规。"""


class TagDefinitionError(ValueError):
    """单个标签定义缺要素或字段非法，属输入不合规。"""


class ExampleConflictError(ValueError):
    """正例/反例集合构造或冲突检测的参数非法。"""


class AmbiguityFlowError(ValueError):
    """歧义处理流程定义非法或状态转换被拒绝。"""


class RelationGraphError(ValueError):
    """标签互斥/层级关系图构造参数非法。"""


class RenderError(ValueError):
    """产物渲染所需的输入对象缺失或字段不可序列化。"""


# ---------------------------------------------------------------------------
# 2. dataclass 数据模型（每个都实现 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Example:
    """一条标注示例：文本 + 来源标识 + 定位 + 说明。"""

    text: str = ""
    source: str = ""
    locator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "source": self.source,
            "locator": self.locator,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Example":
        return cls(
            text=str(payload.get("text", "")),
            source=str(payload.get("source", "")),
            locator=str(payload.get("locator", "")),
            note=str(payload.get("note", "")),
        )


@dataclass
class BoundaryRule:
    """一条边界规则：编号 + 规则文本 + 覆盖的边界类别。"""

    rule_id: str = ""
    text: str = ""
    covers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "text": self.text,
            "covers": list(self.covers),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BoundaryRule":
        raw_covers = payload.get("covers", [])
        covers = [str(x) for x in raw_covers] if isinstance(raw_covers, (list, tuple)) else []
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            text=str(payload.get("text", "")),
            covers=covers,
        )


@dataclass
class TagDefinition:
    """标签 schema：ID/名称/定义/正例/反例/边界规则/歧义引导/版本/关系。"""

    id: str = ""
    name: str = ""
    definition: str = ""
    positive_examples: list[Example] = field(default_factory=list)
    negative_examples: list[Example] = field(default_factory=list)
    boundary_rules: list[BoundaryRule] = field(default_factory=list)
    ambiguity_guide: str = ""
    version: str = ""
    parent: str = ""
    mutually_exclusive_with: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "definition": self.definition,
            "positive_examples": [e.to_dict() for e in self.positive_examples],
            "negative_examples": [e.to_dict() for e in self.negative_examples],
            "boundary_rules": [r.to_dict() for r in self.boundary_rules],
            "ambiguity_guide": self.ambiguity_guide,
            "version": self.version,
            "parent": self.parent,
            "mutually_exclusive_with": list(self.mutually_exclusive_with),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TagDefinition":
        pos = payload.get("positive_examples", [])
        neg = payload.get("negative_examples", [])
        rules = payload.get("boundary_rules", [])
        mtx = payload.get("mutually_exclusive_with", [])
        return cls(
            id=str(payload.get("id", "")),
            name=str(payload.get("name", "")),
            definition=str(payload.get("definition", "")),
            positive_examples=[Example.from_dict(e) for e in pos]
            if isinstance(pos, (list, tuple)) else [],
            negative_examples=[Example.from_dict(e) for e in neg]
            if isinstance(neg, (list, tuple)) else [],
            boundary_rules=[BoundaryRule.from_dict(r) for r in rules]
            if isinstance(rules, (list, tuple)) else [],
            ambiguity_guide=str(payload.get("ambiguity_guide", "")),
            version=str(payload.get("version", "")),
            parent=str(payload.get("parent", "")),
            mutually_exclusive_with=[str(x) for x in mtx]
            if isinstance(mtx, (list, tuple)) else [],
        )


@dataclass
class AmbiguityFlow:
    """歧义处理流程：触发条件→裁决人→裁决依据→归档 + 状态机定义。"""

    trigger_conditions: list[str] = field(default_factory=list)
    adjudicator: str = ""
    adjudication_basis: list[str] = field(default_factory=list)
    archive: str = ""
    states: list[str] = field(default_factory=list)
    initial_state: str = ""
    terminal_state: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "trigger_conditions": list(self.trigger_conditions),
            "adjudicator": self.adjudicator,
            "adjudication_basis": list(self.adjudication_basis),
            "archive": self.archive,
            "states": list(self.states),
            "initial_state": self.initial_state,
            "terminal_state": self.terminal_state,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AmbiguityFlow":
        def as_list(key: str) -> list[str]:
            raw = payload.get(key, [])
            return [str(x) for x in raw] if isinstance(raw, (list, tuple)) else []

        return cls(
            trigger_conditions=as_list("trigger_conditions"),
            adjudicator=str(payload.get("adjudicator", "")),
            adjudication_basis=as_list("adjudication_basis"),
            archive=str(payload.get("archive", "")),
            states=as_list("states"),
            initial_state=str(payload.get("initial_state", "")),
            terminal_state=str(payload.get("terminal_state", "")),
        )


@dataclass
class AnnotationProtocol:
    """整份标注协议：版本、标题、标注对象、标签集合、歧义流程、血缘。"""

    version: str = "v1"
    title: str = ""
    annotation_target: str = ""
    tags: list[TagDefinition] = field(default_factory=list)
    ambiguity_flow: AmbiguityFlow = field(default_factory=AmbiguityFlow)
    data_origin: str = "RESEARCHER_INPUT"
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "title": self.title,
            "annotation_target": self.annotation_target,
            "tags": [t.to_dict() for t in self.tags],
            "ambiguity_flow": self.ambiguity_flow.to_dict(),
            "data_origin": self.data_origin,
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationProtocol":
        raw_tags = payload.get("tags", [])
        raw_flow = payload.get("ambiguity_flow", {})
        return cls(
            version=str(payload.get("version", "v1")),
            title=str(payload.get("title", "")),
            annotation_target=str(payload.get("annotation_target", "")),
            tags=[TagDefinition.from_dict(t) for t in raw_tags]
            if isinstance(raw_tags, (list, tuple)) else [],
            ambiguity_flow=AmbiguityFlow.from_dict(raw_flow)
            if isinstance(raw_flow, Mapping) else AmbiguityFlow(),
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
            notice=str(payload.get("notice", "")),
        )


@dataclass
class SchemaIssue:
    """一条结构校验问题：级别 + 位置 + 说明。"""

    severity: str = "warning"
    path: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "path": self.path,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(
            severity=str(payload.get("severity", "warning")),
            path=str(payload.get("path", "")),
            message=str(payload.get("message", "")),
        )

    def __str__(self) -> str:
        return "[%s] %s: %s" % (self.severity, self.path, self.message)


@dataclass
class ConflictRecord:
    """一条正例/反例冲突记录，含规范化比对依据。"""

    tag_id: str = ""
    tag_name: str = ""
    pos_index: int = -1
    neg_index: int = -1
    positive_text: str = ""
    negative_text: str = ""
    normalized: str = ""
    reasons: list[str] = field(default_factory=list)
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag_id": self.tag_id,
            "tag_name": self.tag_name,
            "pos_index": self.pos_index,
            "neg_index": self.neg_index,
            "positive_text": self.positive_text,
            "negative_text": self.negative_text,
            "normalized": self.normalized,
            "reasons": list(self.reasons),
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConflictRecord":
        reasons = payload.get("reasons", [])
        return cls(
            tag_id=str(payload.get("tag_id", "")),
            tag_name=str(payload.get("tag_name", "")),
            pos_index=int(payload.get("pos_index", -1)),
            neg_index=int(payload.get("neg_index", -1)),
            positive_text=str(payload.get("positive_text", "")),
            negative_text=str(payload.get("negative_text", "")),
            normalized=str(payload.get("normalized", "")),
            reasons=[str(x) for x in reasons] if isinstance(reasons, (list, tuple)) else [],
            severity=str(payload.get("severity", "error")),
        )


@dataclass
class BoundaryCoverage:
    """边界规则统计：逐标签覆盖、空规则清单、标签/类别覆盖率。"""

    per_tag: list[dict[str, Any]] = field(default_factory=list)
    empty_rules: list[dict[str, Any]] = field(default_factory=list)
    tag_coverage: float = 0.0
    category_coverage: float = 0.0
    covered_categories: list[str] = field(default_factory=list)
    total_categories: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "per_tag": list(self.per_tag),
            "empty_rules": list(self.empty_rules),
            "tag_coverage": self.tag_coverage,
            "category_coverage": self.category_coverage,
            "covered_categories": list(self.covered_categories),
            "total_categories": self.total_categories,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BoundaryCoverage":
        per_tag = payload.get("per_tag", [])
        empty = payload.get("empty_rules", [])
        covered = payload.get("covered_categories", [])
        return cls(
            per_tag=[dict(x) for x in per_tag] if isinstance(per_tag, (list, tuple)) else [],
            empty_rules=[dict(x) for x in empty] if isinstance(empty, (list, tuple)) else [],
            tag_coverage=float(payload.get("tag_coverage", 0.0)),
            category_coverage=float(payload.get("category_coverage", 0.0)),
            covered_categories=[str(x) for x in covered]
            if isinstance(covered, (list, tuple)) else [],
            total_categories=int(payload.get("total_categories", 0)),
        )


@dataclass
class RelationGraph:
    """标签互斥/层级关系图与冲突检测结果。"""

    nodes: list[str] = field(default_factory=list)
    mutual_edges: list[list[str]] = field(default_factory=list)
    hierarchy_edges: list[list[str]] = field(default_factory=list)
    cycles: list[list[str]] = field(default_factory=list)
    asymmetries: list[list[str]] = field(default_factory=list)
    hierarchy_conflicts: list[list[str]] = field(default_factory=list)
    unknown_targets: list[list[str]] = field(default_factory=list)
    self_parents: list[str] = field(default_factory=list)
    components: list[list[str]] = field(default_factory=list)
    degree: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": list(self.nodes),
            "mutual_edges": [list(e) for e in self.mutual_edges],
            "hierarchy_edges": [list(e) for e in self.hierarchy_edges],
            "cycles": [list(c) for c in self.cycles],
            "asymmetries": [list(a) for a in self.asymmetries],
            "hierarchy_conflicts": [list(h) for h in self.hierarchy_conflicts],
            "unknown_targets": [list(u) for u in self.unknown_targets],
            "self_parents": list(self.self_parents),
            "components": [list(c) for c in self.components],
            "degree": dict(self.degree),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RelationGraph":
        def pairs(key: str) -> list[list[str]]:
            raw = payload.get(key, [])
            return [[str(x) for x in row] for row in raw] \
                if isinstance(raw, (list, tuple)) else []

        def groups(key: str) -> list[list[str]]:
            raw = payload.get(key, [])
            return [[str(x) for x in row] for row in raw] \
                if isinstance(raw, (list, tuple)) else []

        nodes = payload.get("nodes", [])
        self_parents = payload.get("self_parents", [])
        degree = payload.get("degree", {})
        return cls(
            nodes=[str(x) for x in nodes] if isinstance(nodes, (list, tuple)) else [],
            mutual_edges=pairs("mutual_edges"),
            hierarchy_edges=pairs("hierarchy_edges"),
            cycles=groups("cycles"),
            asymmetries=pairs("asymmetries"),
            hierarchy_conflicts=pairs("hierarchy_conflicts"),
            unknown_targets=pairs("unknown_targets"),
            self_parents=[str(x) for x in self_parents]
            if isinstance(self_parents, (list, tuple)) else [],
            components=groups("components"),
            degree={str(k): int(v) for k, v in degree.items()}
            if isinstance(degree, Mapping) else {},
        )


@dataclass
class ProvenanceReport:
    """示例来源定位与可追溯性统计。"""

    rows: list[dict[str, Any]] = field(default_factory=list)
    missing: list[dict[str, Any]] = field(default_factory=list)
    coverage: float = 0.0
    total: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": list(self.rows),
            "missing": list(self.missing),
            "coverage": self.coverage,
            "total": self.total,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProvenanceReport":
        rows = payload.get("rows", [])
        missing = payload.get("missing", [])
        return cls(
            rows=[dict(x) for x in rows] if isinstance(rows, (list, tuple)) else [],
            missing=[dict(x) for x in missing] if isinstance(missing, (list, tuple)) else [],
            coverage=float(payload.get("coverage", 0.0)),
            total=int(payload.get("total", 0)),
        )


@dataclass
class AmbiguityCase:
    """单个歧义案例的状态机实例：可真实推进、终态拒动作。"""

    case_id: str = ""
    trigger: str = ""
    current_state: str = ""
    terminal_state: str = ""
    adjudicator: str = ""
    basis: list[str] = field(default_factory=list)
    archive_ref: str = ""
    evidence_ref: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "trigger": self.trigger,
            "current_state": self.current_state,
            "terminal_state": self.terminal_state,
            "adjudicator": self.adjudicator,
            "basis": list(self.basis),
            "archive_ref": self.archive_ref,
            "evidence_ref": self.evidence_ref,
            "history": list(self.history),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AmbiguityCase":
        basis = payload.get("basis", [])
        history = payload.get("history", [])
        return cls(
            case_id=str(payload.get("case_id", "")),
            trigger=str(payload.get("trigger", "")),
            current_state=str(payload.get("current_state", "")),
            terminal_state=str(payload.get("terminal_state", "")),
            adjudicator=str(payload.get("adjudicator", "")),
            basis=[str(x) for x in basis] if isinstance(basis, (list, tuple)) else [],
            archive_ref=str(payload.get("archive_ref", "")),
            evidence_ref=str(payload.get("evidence_ref", "")),
            history=[dict(x) for x in history] if isinstance(history, (list, tuple)) else [],
            created_at=str(payload.get("created_at", "")),
        )

    def advance(self, target: str, *, actor: str,
                basis: Sequence[str] | None = None,
                evidence_ref: str = "", ts: str = "") -> dict[str, Any]:
        """按状态图推进一次转换；终态或非法转换抛 AmbiguityFlowError。"""
        if self.current_state == self.terminal_state:
            raise AmbiguityFlowError(
                TERMINAL_REJECT_TOKEN + ": 归档为终态后拒绝任何后续变更")
        allowed = AMBIGUITY_TRANSITIONS.get(self.current_state, frozenset())
        if target not in allowed:
            raise AmbiguityFlowError(
                "illegal_transition: %s -> %s" % (self.current_state, target))
        record = {
            "from": self.current_state,
            "to": target,
            "actor": actor,
            "ts": ts or io.utc_now_iso(),
            "basis": list(basis or []),
            "evidence_ref": evidence_ref or "",
        }
        self.history.append(record)
        self.current_state = target
        if target == "adjudicating":
            self.adjudicator = actor
            self.basis = list(basis or [])
        if target == "archived":
            self.archive_ref = evidence_ref or ""
            self.evidence_ref = evidence_ref or ""
        return record

    def try_advance(self, target: str, **kwargs: Any) -> tuple[bool, str]:
        """不抛异常地尝试推进；返回 (是否成功, 说明)。终态返回失败说明。"""
        try:
            self.advance(target, **kwargs)
            return True, "transition_accepted"
        except AmbiguityFlowError as exc:
            return False, str(exc)


# ---------------------------------------------------------------------------
# 3. 内联真实工具函数（文本规范化 / 数值内核 / 解析）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 归一化：全角 ASCII 转半角、兼容字符合并。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_example_text(text: str) -> str:
    """示例文本规范化：NFKC + 小写 + 空白折叠（保留标点差异）。"""
    folded = fold_unicode(text)
    return normalize_whitespace(folded).lower()


def canonical_example_text(text: str) -> str:
    """示例文本激进规范化：仅保留字母数字（含汉字），用于标点差异比对。"""
    folded = fold_unicode(text).lower()
    return "".join(WORD_PATTERN.findall(folded))


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离 DP，内联实现，不依赖第三方库。"""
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
            cost = 0 if ca == cb else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度 1 - dist/max_len。"""
    a = str(left)
    b = str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def jaro_similarity(left: str, right: str) -> float:
    """Jaro 相似度：匹配窗口 + 换位计数，标准实现。"""
    s1 = str(left)
    s2 = str(right)
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    if len1 == 0 or len2 == 0:
        return 0.0
    window = max(len1, len2) // 2 - 1
    if window < 0:
        window = 0
    flags1 = [False] * len1
    flags2 = [False] * len2
    matches = 0
    for i, ch in enumerate(s1):
        lo = max(0, i - window)
        hi = min(len2, i + window + 1)
        for j in range(lo, hi):
            if not flags2[j] and s2[j] == ch:
                flags1[i] = True
                flags2[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    seq1 = [s1[i] for i in range(len1) if flags1[i]]
    seq2 = [s2[j] for j in range(len2) if flags2[j]]
    transpositions = sum(1 for x, y in zip(seq1, seq2) if x != y) // 2
    return (matches / len1 + matches / len2
            + (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: str, right: str, *, prefix_scale: float = 0.1) -> float:
    """Jaro-Winkler：对公共前缀加权，前缀最多计 4 个字符。"""
    jaro = jaro_similarity(left, right)
    s1 = str(left)
    s2 = str(right)
    prefix = 0
    for a, b in zip(s1[:4], s2[:4]):
        if a != b:
            break
        prefix += 1
    return jaro + prefix * prefix_scale * (1.0 - jaro)


def token_jaccard(left: str, right: str) -> float:
    """词集合 Jaccard：|交集| / |并集|。"""
    a = set(WORD_PATTERN.findall(fold_unicode(left).lower()))
    b = set(WORD_PATTERN.findall(fold_unicode(right).lower()))
    if not a and not b:
        return 1.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def normalize_tag_name(name: str) -> str:
    return normalize_whitespace(name)


def validate_tag_id(tag_id: str) -> bool:
    return bool(TAG_ID_RE.match(str(tag_id).strip()))


def validate_locator(locator: str) -> bool:
    return bool(LOCATOR_RE.match(str(locator).strip()))


def parse_version(raw: str) -> tuple[int, int, int]:
    """解析 vMAJOR.MINOR.PATCH，非法即抛 ProtocolSchemaError。"""
    match = VERSION_RE.match(str(raw).strip())
    if match is None:
        raise ProtocolSchemaError(
            "版本号不符合 vMAJOR.MINOR.PATCH 形式: %r" % (raw,))
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def compare_version(left: str, right: str) -> int:
    """语义化版本比较，返回 -1 / 0 / 1。"""
    a = parse_version(left)
    b = parse_version(right)
    return (a > b) - (a < b)


def normalize_version(raw: str) -> str:
    """把 1.2.3 / v1.2.3 统一成 v1.2.3。"""
    major, minor, patch = parse_version(raw)
    return "v%d.%d.%d" % (major, minor, patch)


def bump_version(raw: str, part: str) -> str:
    """按 major/minor/patch 递增版本号。"""
    if part not in VERSION_PART:
        raise ProtocolSchemaError("未知版本递增位: %r" % (part,))
    major, minor, patch = parse_version(raw)
    if part == "major":
        return "v%d.0.0" % (major + 1,)
    if part == "minor":
        return "v%d.%d.0" % (major, minor + 1)
    return "v%d.%d.%d" % (major, minor, patch + 1)


def sha256_hex(text: str) -> str:
    """内联 SHA-256，返回 64 位十六进制摘要。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def percentile(values: Sequence[float], q: float) -> float:
    """线性插值分位数（与常用默认口径一致）。"""
    data = sorted(float(v) for v in values)
    if not data:
        return 0.0
    if q <= 0.0:
        return float(data[0])
    if q >= 1.0:
        return float(data[-1])
    pos = (len(data) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(data) - 1)
    frac = pos - lo
    return float(data[lo] + (data[hi] - data[lo]) * frac)


class DisjointSet:
    """并查集：用于关系图连通分量计算（带路径压缩与按秩合并）。"""

    def __init__(self, items: Iterable[str]) -> None:
        self.parent: dict[str, str] = {}
        self.rank: dict[str, int] = {}
        for item in items:
            self.parent[str(item)] = str(item)
            self.rank[str(item)] = 0

    def find(self, item: str) -> str:
        key = str(item)
        if key not in self.parent:
            self.parent[key] = key
            self.rank[key] = 0
        root = key
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[key] != root:
            nxt = self.parent[key]
            self.parent[key] = root
            key = nxt
        return root

    def union(self, a: str, b: str) -> None:
        ra = self.find(a)
        rb = self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            self.parent[ra] = rb
        elif self.rank[ra] > self.rank[rb]:
            self.parent[rb] = ra
        else:
            self.parent[rb] = ra
            self.rank[ra] += 1

    def components(self) -> list[list[str]]:
        groups: dict[str, list[str]] = {}
        for key in sorted(self.parent):
            groups.setdefault(self.find(key), []).append(key)
        return sorted((sorted(g) for g in groups.values()), key=lambda g: g[0])

    def count(self) -> int:
        return len(self.components())


def is_ancestor(candidate: str, node: str, parent: Mapping[str, str],
                idset: set[str]) -> bool:
    """判断 candidate 是否为 node 的祖先（沿 parent 链向上）。"""
    cur = str(parent.get(node, ""))
    seen: set[str] = set()
    while cur and cur in idset and cur not in seen:
        if cur == candidate:
            return True
        seen.add(cur)
        cur = str(parent.get(cur, ""))
    return False


def detect_parent_cycles(parent: Mapping[str, str],
                         idset: set[str]) -> list[list[str]]:
    """三色 DFS 检测 parent 链上的环，返回去重后的环节点序列。"""
    color: dict[str, int] = {}
    found: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        color[node] = 1
        stack.append(node)
        nxt = str(parent.get(node, ""))
        if nxt in idset:
            state = color.get(nxt, 0)
            if state == 1:
                idx = stack.index(nxt) if nxt in stack else 0
                found.append(stack[idx:] + [nxt])
            elif state == 0:
                visit(nxt, stack)
        stack.pop()
        color[node] = 2

    for node in sorted(idset):
        if color.get(node, 0) == 0:
            visit(node, [])
    unique: list[list[str]] = []
    seen: set[frozenset[str]] = set()
    for cycle in found:
        signature = frozenset(cycle)
        if signature not in seen:
            seen.add(signature)
            unique.append(cycle)
    return unique


def flow_shortest_path(flow: AmbiguityFlow) -> list[str]:
    """BFS 求初始状态到终态的最短合法状态序列。"""
    if flow.initial_state == flow.terminal_state:
        return [flow.initial_state]
    queue: deque[list[str]] = deque([[flow.initial_state]])
    visited: set[str] = {flow.initial_state}
    while queue:
        path = queue.popleft()
        for nxt in sorted(AMBIGUITY_TRANSITIONS.get(path[-1], frozenset())):
            if nxt in visited:
                continue
            extended = path + [nxt]
            if nxt == flow.terminal_state:
                return extended
            visited.add(nxt)
            queue.append(extended)
    return []


def flow_reachable(flow: AmbiguityFlow) -> bool:
    """从初始状态是否可经状态图到达终态。"""
    return bool(flow_shortest_path(flow))


def resolve_config(overrides: Mapping[str, Any]) -> dict[str, Any]:
    """合并默认方法学参数与覆盖值，并做类型强转与下界约束。"""
    resolved: dict[str, Any] = {}
    for key, default in CONFIG_DEFAULTS.items():
        raw = overrides.get(key, None)
        if raw is None:
            resolved[key] = default
            continue
        if isinstance(default, bool):
            resolved[key] = bool(raw)
        elif isinstance(default, int):
            resolved[key] = int(raw)
        elif isinstance(default, float):
            resolved[key] = float(raw)
        elif isinstance(default, tuple):
            resolved[key] = tuple(str(x) for x in raw) \
                if isinstance(raw, (list, tuple)) else default
        else:
            resolved[key] = type(default)(raw)
    for key in ("min_definition_chars", "min_positive_examples",
                "min_negative_examples", "min_boundary_rules"):
        if resolved[key] < 1:
            resolved[key] = 1
    if not 0.0 <= resolved["near_duplicate_threshold"] <= 1.0:
        resolved["near_duplicate_threshold"] = 0.92
    if resolved["provenance_key_length"] < 8:
        resolved["provenance_key_length"] = 8
    if resolved["provenance_key_length"] > 64:
        resolved["provenance_key_length"] = 64
    return resolved


def effective_config(ctx: Any) -> dict[str, Any]:
    """从 RunContext 读取可被 config_value() 覆盖的方法学参数。"""
    overrides = {key: ctx.config_value(key, None) for key in CONFIG_DEFAULTS}
    return resolve_config(overrides)


# ---------------------------------------------------------------------------
# 4. 核心算法：把"标注协议设计"变成可复算的校验与度量
# ---------------------------------------------------------------------------


def validate_tag_elements(tag: TagDefinition,
                          config: Mapping[str, Any]) -> list[SchemaIssue]:
    """标签四要素完整性校验：定义/正例/反例/边界规则缺任一即 error。"""
    issues: list[SchemaIssue] = []
    tid = str(tag.id).strip() or "(no-id)"
    if not validate_tag_id(tag.id):
        issues.append(SchemaIssue("error", "%s.id" % tid,
                                  "标签 ID 非法（应匹配 %s）" % TAG_ID_RE.pattern))
    name = normalize_tag_name(tag.name)
    if not name:
        issues.append(SchemaIssue("error", "%s.name" % tid, "标签名为空"))
    elif not TAG_NAME_RE.match(name):
        issues.append(SchemaIssue("error", "%s.name" % tid,
                                  "标签名非法: %r" % name))
    definition = str(tag.definition).strip()
    if len(definition) < int(config["min_definition_chars"]):
        issues.append(SchemaIssue(
            "error", "%s.definition" % tid,
            "定义过短或缺失（需 >= %d 字符）" % int(config["min_definition_chars"])))
    positive = [e for e in tag.positive_examples if str(e.text).strip()]
    negative = [e for e in tag.negative_examples if str(e.text).strip()]
    boundary = [r for r in tag.boundary_rules if str(r.text).strip()]
    if len(positive) < int(config["min_positive_examples"]):
        issues.append(SchemaIssue(
            "error", "%s.positive_examples" % tid,
            "正例不足（需 >= %d 条非空）" % int(config["min_positive_examples"])))
    if len(negative) < int(config["min_negative_examples"]):
        issues.append(SchemaIssue(
            "error", "%s.negative_examples" % tid,
            "反例不足（需 >= %d 条非空）" % int(config["min_negative_examples"])))
    if len(boundary) < int(config["min_boundary_rules"]):
        issues.append(SchemaIssue(
            "error", "%s.boundary_rules" % tid,
            "边界规则不足（需 >= %d 条非空）" % int(config["min_boundary_rules"])))
    # schema 附加字段以 warning 呈现，不构成四要素硬失败。
    if not str(tag.ambiguity_guide).strip():
        issues.append(SchemaIssue("warning", "%s.ambiguity_guide" % tid,
                                  "缺歧义引导文字"))
    if not str(tag.version).strip():
        issues.append(SchemaIssue("warning", "%s.version" % tid, "缺标签级版本号"))
    else:
        try:
            parse_version(tag.version)
        except ProtocolSchemaError:
            issues.append(SchemaIssue("warning", "%s.version" % tid,
                                      "标签级版本号格式不合规"))
    # 同一标签内部，正例列表/反例列表自身的重复文本以 warning 记录。
    for label, rows in (("positive", tag.positive_examples),
                        ("negative", tag.negative_examples)):
        seen: set[str] = set()
        for idx, ex in enumerate(rows):
            key = canonical_example_text(ex.text)
            if key and key in seen:
                issues.append(SchemaIssue(
                    "warning", "%s.%s[%d]" % (tid, label, idx),
                    "示例文本在同一列表内重复"))
            seen.add(key)
    return issues


def validate_all_tag_elements(tags: Sequence[TagDefinition],
                              config: Mapping[str, Any]) -> list[SchemaIssue]:
    """汇总逐标签校验，另检查标签 ID 重复。"""
    issues: list[SchemaIssue] = []
    seen: set[str] = set()
    for tag in tags:
        issues.extend(validate_tag_elements(tag, config))
        key = str(tag.id).strip().lower()
        if key and key in seen:
            issues.append(SchemaIssue("error", "tags.%s" % tag.id,
                                      "标签 ID 重复"))
        seen.add(key)
    return issues


def detect_example_conflicts(tags: Sequence[TagDefinition],
                             config: Mapping[str, Any]) -> list[ConflictRecord]:
    """正例与反例冲突检测：同一文本不得同时为正例与反例。

    三层比对：
      1. 规范化后相等（NFKC + 小写 + 空白折叠）；
      2. 激进规范化后相等（去标点，仅留字母数字与汉字）；
      3. 可选：编辑距离相似度超阈值的近似重复（仅 warning）。
    """
    if not isinstance(tags, Sequence):
        raise ExampleConflictError("tags 必须是序列")
    conflicts: list[ConflictRecord] = []
    threshold = float(config["near_duplicate_threshold"])
    enable_near = bool(config["enable_near_duplicate_warning"])
    for tag in tags:
        for i, positive in enumerate(tag.positive_examples):
            if not str(positive.text).strip():
                continue
            for j, negative in enumerate(tag.negative_examples):
                if not str(negative.text).strip():
                    continue
                reasons: list[str] = []
                norm_pos = normalize_example_text(positive.text)
                norm_neg = normalize_example_text(negative.text)
                if norm_pos == norm_neg:
                    reasons.append("normalized_equal")
                if canonical_example_text(positive.text) == \
                        canonical_example_text(negative.text):
                    if "normalized_equal" not in reasons:
                        reasons.append("canonical_equal")
                if not reasons and enable_near:
                    similarity = normalized_similarity(norm_pos, norm_neg)
                    if similarity >= threshold:
                        reasons.append("near_duplicate")
                if not reasons:
                    continue
                hard = any(r in ("normalized_equal", "canonical_equal")
                           for r in reasons)
                conflicts.append(ConflictRecord(
                    tag_id=tag.id,
                    tag_name=tag.name,
                    pos_index=i,
                    neg_index=j,
                    positive_text=positive.text,
                    negative_text=negative.text,
                    normalized=norm_pos,
                    reasons=reasons,
                    severity="error" if hard else "warning",
                ))
    return conflicts


def analyze_boundary_rules(tags: Sequence[TagDefinition],
                           config: Mapping[str, Any]) -> BoundaryCoverage:
    """边界规则覆盖率与空规则检测：逐标签覆盖 + 全局类别覆盖。"""
    categories = tuple(str(x) for x in config["boundary_categories"])
    category_set = set(categories)
    per_tag: list[dict[str, Any]] = []
    empty_rules: list[dict[str, Any]] = []
    covered: set[str] = set()
    for tag in tags:
        nonempty = [r for r in tag.boundary_rules if str(r.text).strip()]
        for rule in tag.boundary_rules:
            if not str(rule.text).strip():
                empty_rules.append({"tag_id": tag.id, "rule_id": rule.rule_id})
                continue
            for category in rule.covers:
                if category in category_set:
                    covered.add(category)
        tag_categories = sorted({c for r in nonempty for c in r.covers
                                 if c in category_set})
        per_tag.append({
            "tag_id": tag.id,
            "total_rules": len(tag.boundary_rules),
            "nonempty_rules": len(nonempty),
            "has_rule": bool(nonempty),
            "covers": tag_categories,
        })
    tag_coverage = (sum(1 for p in per_tag if p["has_rule"]) / len(per_tag)) \
        if per_tag else 0.0
    category_coverage = (len(covered) / len(categories)) if categories else 0.0
    return BoundaryCoverage(
        per_tag=per_tag,
        empty_rules=empty_rules,
        tag_coverage=float(tag_coverage),
        category_coverage=float(category_coverage),
        covered_categories=sorted(covered),
        total_categories=len(categories),
    )


def validate_ambiguity_flow(flow: AmbiguityFlow) -> list[SchemaIssue]:
    """歧义处理流程成文校验：四要素齐全 + 状态机合法 + 终态拒动作。"""
    issues: list[SchemaIssue] = []
    if len(flow.trigger_conditions) < 1:
        issues.append(SchemaIssue("error", "ambiguity_flow.trigger_conditions",
                                  "缺触发条件"))
    if not str(flow.adjudicator).strip():
        issues.append(SchemaIssue("error", "ambiguity_flow.adjudicator",
                                  "缺裁决人"))
    if len(flow.adjudication_basis) < 1:
        issues.append(SchemaIssue("error", "ambiguity_flow.adjudication_basis",
                                  "缺裁决依据"))
    if not str(flow.archive).strip():
        issues.append(SchemaIssue("error", "ambiguity_flow.archive",
                                  "缺归档方式"))
    if not flow.states:
        issues.append(SchemaIssue("error", "ambiguity_flow.states",
                                  "缺状态机状态列表"))
    if flow.initial_state not in flow.states:
        issues.append(SchemaIssue("error", "ambiguity_flow.initial_state",
                                  "初始状态不在状态列表内"))
    if flow.terminal_state not in flow.states:
        issues.append(SchemaIssue("error", "ambiguity_flow.terminal_state",
                                  "终态不在状态列表内"))
    for state in flow.states:
        if state not in AMBIGUITY_TRANSITIONS:
            issues.append(SchemaIssue("error", "ambiguity_flow.states.%s" % state,
                                      "状态未定义合法转换"))
    if not flow_reachable(flow):
        issues.append(SchemaIssue("error", "ambiguity_flow.reachability",
                                  "初始状态无法经状态图到达终态"))
    if AMBIGUITY_TRANSITIONS.get(flow.terminal_state):
        issues.append(SchemaIssue("error", "ambiguity_flow.terminal_state",
                                  "终态存在出边，不会拒绝后续动作"))
    return issues


def build_ambiguity_case(flow: AmbiguityFlow) -> tuple[AmbiguityCase, bool,
                                                       list[dict[str, Any]]]:
    """真实把一条歧义案例沿状态机推进到终态，并验证终态拒动作。"""
    path = flow_shortest_path(flow)
    if not path:
        raise AmbiguityFlowError("无法构造从初始状态到终态的合法路径")
    case = AmbiguityCase(
        case_id="AMB-031-001",
        trigger=(flow.trigger_conditions[0] if flow.trigger_conditions else ""),
        current_state=flow.initial_state,
        terminal_state=flow.terminal_state,
        created_at=io.utc_now_iso(),
    )
    log: list[dict[str, Any]] = []
    for target in path[1:]:
        actor = flow.adjudicator if target in ("adjudicating", "archived") \
            else "标注者"
        basis = flow.adjudication_basis if target == "adjudicating" else None
        evidence = flow.archive if target == "archived" else ""
        record = case.advance(target, actor=actor, basis=basis,
                              evidence_ref=evidence)
        log.append(record)
    accepted, reason = case.try_advance("detected", actor="标注者")
    terminal_rejected = (not accepted) and (TERMINAL_REJECT_TOKEN in reason)
    return case, terminal_rejected, log


def build_relation_graph(tags: Sequence[TagDefinition]) -> RelationGraph:
    """标签互斥/层级关系图：对称性、无环、祖先-互斥冲突、连通分量。"""
    if not isinstance(tags, Sequence):
        raise RelationGraphError("tags 必须是序列")
    nodes = [str(t.id) for t in tags]
    idset = set(nodes)
    parent: dict[str, str] = {t.id: str(t.parent or "").strip() for t in tags}
    mtx: dict[str, list[str]] = {
        t.id: [str(x) for x in t.mutually_exclusive_with] for t in tags
    }
    mutual_edges: list[list[str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for a in sorted(mtx):
        for b in sorted(mtx[a]):
            pair = tuple(sorted((a, b)))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                mutual_edges.append([pair[0], pair[1]])
    asymmetries: list[list[str]] = []
    for a in nodes:
        for b in mtx.get(a, []):
            if b in idset and a not in mtx.get(b, []):
                asymmetries.append([a, b])
    unknown: list[list[str]] = []
    for a in nodes:
        for b in mtx.get(a, []):
            if b not in idset:
                unknown.append([a, b])
        par = parent.get(a, "")
        if par and par not in idset:
            unknown.append([a, par])
    self_parents = [a for a in nodes if parent.get(a, "") == a]
    hierarchy_edges: list[list[str]] = [
        [t.id, parent[t.id]] for t in tags
        if parent.get(t.id) and parent[t.id] in idset
    ]
    cycles = detect_parent_cycles(parent, idset)
    hierarchy_conflicts: list[list[str]] = []
    for a, b in mutual_edges:
        if is_ancestor(a, b, parent, idset) or is_ancestor(b, a, parent, idset):
            hierarchy_conflicts.append([a, b])
    disjoint = DisjointSet(nodes)
    for a, b in mutual_edges:
        disjoint.union(a, b)
    for a, b in hierarchy_edges:
        disjoint.union(a, b)
    degree: dict[str, int] = {n: 0 for n in nodes}
    for a, b in mutual_edges + hierarchy_edges:
        degree[a] = degree.get(a, 0) + 1
        degree[b] = degree.get(b, 0) + 1
    return RelationGraph(
        nodes=nodes,
        mutual_edges=mutual_edges,
        hierarchy_edges=hierarchy_edges,
        cycles=cycles,
        asymmetries=asymmetries,
        hierarchy_conflicts=hierarchy_conflicts,
        unknown_targets=unknown,
        self_parents=self_parents,
        components=disjoint.components(),
        degree=degree,
    )


def analyze_example_provenance(tags: Sequence[TagDefinition]) -> ProvenanceReport:
    """示例来源定位与可追溯性：source + locator + 稳定 provenance_key。"""
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for tag in tags:
        for kind, examples in (("positive", tag.positive_examples),
                               ("negative", tag.negative_examples)):
            for idx, ex in enumerate(examples):
                source = str(ex.source).strip()
                locator = str(ex.locator).strip()
                valid = bool(source) and bool(locator) and validate_locator(locator)
                key = sha256_hex("%s|%s|%s" % (
                    source, locator, canonical_example_text(ex.text)))
                rows.append({
                    "tag_id": tag.id,
                    "kind": kind,
                    "index": idx,
                    "text": ex.text,
                    "source": source,
                    "locator": locator,
                    "note": ex.note,
                    "valid": valid,
                    "provenance_key": key,
                })
                if not valid:
                    missing.append({
                        "tag_id": tag.id,
                        "kind": kind,
                        "index": idx,
                        "reason": "source_or_locator_invalid",
                    })
    coverage = (len(rows) - len(missing)) / len(rows) if rows else 0.0
    return ProvenanceReport(rows=rows, missing=missing,
                            coverage=float(coverage), total=len(rows))


def protocol_fingerprint(protocol: AnnotationProtocol) -> str:
    """协议指纹：对规范化内容做确定性 JSON 后取 SHA-256。

    规范化包含：版本号归一化、标题/对象空白折叠、标签按 ID 排序、
    示例取激进规范化文本并排序、边界规则空白折叠并排序、关系目标排序、
    歧义流程字段排序。相同语义内容必得相同指纹。
    """
    try:
        version = normalize_version(protocol.version)
    except ProtocolSchemaError:
        version = str(protocol.version).strip()
    tag_payload: list[dict[str, Any]] = []
    for tag in sorted(protocol.tags, key=lambda t: str(t.id)):
        tag_payload.append({
            "id": str(tag.id).strip(),
            "name": normalize_tag_name(tag.name),
            "definition": normalize_whitespace(tag.definition),
            "positive": sorted(canonical_example_text(e.text)
                               for e in tag.positive_examples),
            "negative": sorted(canonical_example_text(e.text)
                               for e in tag.negative_examples),
            "boundary": sorted(normalize_whitespace(r.text)
                               for r in tag.boundary_rules),
            "boundary_covers": sorted(
                c for r in tag.boundary_rules for c in r.covers),
            "ambiguity_guide": normalize_whitespace(tag.ambiguity_guide),
            "version": str(tag.version).strip(),
            "parent": str(tag.parent).strip(),
            "mutually_exclusive_with": sorted(
                str(x) for x in tag.mutually_exclusive_with),
        })
    flow = protocol.ambiguity_flow
    flow_payload = {
        "trigger_conditions": sorted(normalize_whitespace(x)
                                     for x in flow.trigger_conditions),
        "adjudicator": normalize_whitespace(flow.adjudicator),
        "adjudication_basis": sorted(normalize_whitespace(x)
                                     for x in flow.adjudication_basis),
        "archive": normalize_whitespace(flow.archive),
        "states": list(flow.states),
        "initial_state": flow.initial_state,
        "terminal_state": flow.terminal_state,
    }
    canonical = {
        "version": version,
        "title": normalize_whitespace(protocol.title),
        "annotation_target": normalize_whitespace(protocol.annotation_target),
        "tags": tag_payload,
        "ambiguity_flow": flow_payload,
    }
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
    return sha256_hex(payload)


def completeness_score(tags: Sequence[TagDefinition],
                       config: Mapping[str, Any]) -> float:
    """四要素完整度：每标签按 定义/正例/反例/边界 各 0.25 加权。"""
    if not tags:
        return 0.0
    total = 0.0
    for tag in tags:
        score = 0.0
        if len(str(tag.definition).strip()) >= int(config["min_definition_chars"]):
            score += 0.25
        if len([e for e in tag.positive_examples if str(e.text).strip()]) >= \
                int(config["min_positive_examples"]):
            score += 0.25
        if len([e for e in tag.negative_examples if str(e.text).strip()]) >= \
                int(config["min_negative_examples"]):
            score += 0.25
        if len([r for r in tag.boundary_rules if str(r.text).strip()]) >= \
                int(config["min_boundary_rules"]):
            score += 0.25
        total += score
    return total / len(tags)


# ---------------------------------------------------------------------------
# 5. 输入装载（缺输入由框架阻塞，绝不造假）
# ---------------------------------------------------------------------------


def load_protocol(ctx: Any) -> AnnotationProtocol:
    """从 require_input 读取标注协议草稿并标注数据血缘来源。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise ProtocolSchemaError("%s.json 顶层必须是对象" % INPUT_NAME)
    protocol = AnnotationProtocol.from_dict(raw)
    protocol.data_origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest \
        else "RESEARCHER_INPUT"
    if not protocol.notice.strip():
        protocol.notice = str(raw.get("notice", ""))
    return protocol


def probe_upstreams(ctx: Any) -> tuple[dict[int, bool], list[str]]:
    """可选读取上游 028/029：存在则纳入血缘，缺失不作失败并如实记录。"""
    status: dict[int, bool] = {}
    notes: list[str] = []
    for num in UPSTREAM_NUMS:
        try:
            view = ctx.upstream(num, optional=True)
            available = view is not None and view.exists
            status[num] = bool(available)
            notes.append("upstream_%03d: %s" % (
                num, "available" if available else "unavailable"))
        except Exception as exc:  # noqa: BLE001
            status[num] = False
            notes.append("upstream_%03d: probe_error %s" % (num, type(exc).__name__))
    return status, notes


# ---------------------------------------------------------------------------
# 6. 产物渲染（主产物 Markdown + 结构化 JSON/CSV/JSONL + 自测/核验记录）
# ---------------------------------------------------------------------------


def render_tag_rows(protocol: AnnotationProtocol) -> list[dict[str, Any]]:
    """每标签一行，供 031_tags.csv 使用。"""
    rows: list[dict[str, Any]] = []
    for tag in protocol.tags:
        nonempty = [r for r in tag.boundary_rules if str(r.text).strip()]
        rows.append({
            "tag_id": tag.id,
            "name": tag.name,
            "definition_chars": len(str(tag.definition).strip()),
            "positive_count": len(tag.positive_examples),
            "negative_count": len(tag.negative_examples),
            "boundary_count": len(tag.boundary_rules),
            "boundary_nonempty": len(nonempty),
            "ambiguity_guide": tag.ambiguity_guide,
            "version": tag.version,
            "parent": tag.parent,
            "mutually_exclusive_with": "|".join(tag.mutually_exclusive_with),
            "definition": tag.definition,
        })
    return rows


def render_example_rows(protocol: AnnotationProtocol,
                        provenance: ProvenanceReport) -> list[dict[str, Any]]:
    """每示例一行，含来源定位与可追溯 key，供 031_examples.csv 使用。"""
    rows: list[dict[str, Any]] = []
    for record in provenance.rows:
        rows.append({
            "tag_id": record["tag_id"],
            "kind": record["kind"],
            "index": record["index"],
            "text": record["text"],
            "source": record["source"],
            "locator": record["locator"],
            "note": record["note"],
            "valid": int(bool(record["valid"])),
            "provenance_key": record["provenance_key"],
        })
    return rows


def render_relation_rows(graph: RelationGraph) -> list[dict[str, Any]]:
    """把冲突图边与问题记录渲染成 JSONL 记录。"""
    rows: list[dict[str, Any]] = []
    for a, b in graph.mutual_edges:
        rows.append({"record": "edge", "kind": "mutual_exclusion",
                     "source": a, "target": b})
    for a, b in graph.hierarchy_edges:
        rows.append({"record": "edge", "kind": "hierarchy",
                     "source": a, "target": b})
    for cycle in graph.cycles:
        rows.append({"record": "issue", "kind": "cycle", "nodes": cycle})
    for a, b in graph.asymmetries:
        rows.append({"record": "issue", "kind": "asymmetry",
                     "source": a, "target": b})
    for a, b in graph.hierarchy_conflicts:
        rows.append({"record": "issue", "kind": "hierarchy_mutual_conflict",
                     "source": a, "target": b})
    for a, b in graph.unknown_targets:
        rows.append({"record": "issue", "kind": "unknown_target",
                     "source": a, "target": b})
    for node in graph.self_parents:
        rows.append({"record": "issue", "kind": "self_parent", "source": node})
    for idx, component in enumerate(graph.components, 1):
        rows.append({"record": "component", "index": idx, "nodes": component})
    return rows


def render_protocol_json(protocol: AnnotationProtocol, *, fingerprint: str,
                         version_info: Mapping[str, Any],
                         config: Mapping[str, Any],
                         metrics: Mapping[str, Any]) -> dict[str, Any]:
    """结构化协议 JSON：完整协议 + 指纹 + 版本 + schema 声明 + 指标。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "protocol": protocol.to_dict(),
        "protocol_fingerprint": fingerprint,
        "version_info": dict(version_info),
        "schema": {
            "required_tag_fields": list(REQUIRED_TAG_FIELDS),
            "four_elements": list(FOUR_ELEMENTS),
            "boundary_categories": list(config["boundary_categories"]),
            "ambiguity_states": sorted(AMBIGUITY_TRANSITIONS.keys()),
        },
        "metrics": dict(metrics),
        "data_origin": protocol.data_origin,
        "notice": protocol.notice,
    }


def render_markdown(protocol: AnnotationProtocol, *,
                    issues: Sequence[SchemaIssue],
                    conflicts: Sequence[ConflictRecord],
                    boundary: BoundaryCoverage,
                    graph: RelationGraph,
                    provenance: ProvenanceReport,
                    case: AmbiguityCase,
                    transitions: Sequence[dict[str, Any]],
                    terminal_rejected: bool,
                    fingerprint: str,
                    version_info: Mapping[str, Any],
                    checks: Sequence[Check],
                    config: Mapping[str, Any],
                    upstream_status: Mapping[int, bool],
                    metrics: Mapping[str, Any]) -> str:
    """主产物 031_annotation_v1.md：把校验结果与协议内容完整成文。"""
    lines: list[str] = []
    lines.append("# 标注手册 %s：%s" % (
        version_info.get("normalized", protocol.version), protocol.title))
    lines.append("")
    lines.append("- 步骤：031/100 · annotation_protocol_v1")
    lines.append("- 生成时间（UTC）：%s" % io.utc_now_iso())
    lines.append("- 版本号：%s（原始 %s）" % (
        version_info.get("normalized", ""), version_info.get("raw", "")))
    lines.append("- 协议指纹（SHA-256）：`%s`" % fingerprint)
    lines.append("- 数据来源：%s" % protocol.data_origin)
    lines.append("- 数据声明：%s" % (protocol.notice or "（无额外声明）"))
    lines.append("- 标注对象：%s" % (protocol.annotation_target or "（未填写）"))
    upstream_desc = "，".join(
        "%03d=%s" % (num, "可用" if upstream_status.get(num) else "不可用")
        for num in sorted(UPSTREAM_NUMS))
    lines.append("- 可选上游血缘：%s（缺失不作失败）" % upstream_desc)
    lines.append("")
    lines.append("> 本文件由程序渲染；标签定义、正例、反例、边界规则与歧义流程"
                 "均来自输入材料。程序不代写研究内容，不把格式校验说成质量达标。")
    lines.append("")
    lines.append("> 原始验收标准：%s" % spec_of(STEP_NUM).acceptance)
    lines.append("")

    lines.append("## 1. 标签 schema 总览")
    lines.append("")
    lines.append(io.markdown_table(
        ["标签 ID", "名称", "定义字数", "正例", "反例", "边界", "非空边界",
         "歧义引导", "版本", "父标签", "互斥标签"],
        [[t.id, t.name, len(str(t.definition).strip()),
          len(t.positive_examples), len(t.negative_examples),
          len(t.boundary_rules),
          len([r for r in t.boundary_rules if str(r.text).strip()]),
          "有" if str(t.ambiguity_guide).strip() else "无",
          t.version or "（空）", t.parent or "（顶层）",
          ", ".join(t.mutually_exclusive_with) or "（无）"]
         for t in protocol.tags],
    ))
    lines.append("schema 必备字段：%s。" % ", ".join(REQUIRED_TAG_FIELDS))
    lines.append("四要素（缺任一即判不合格）：%s。" % ", ".join(FOUR_ELEMENTS))
    lines.append("")

    lines.append("## 2. 标签逐条定义（定义 / 正例 / 反例 / 边界规则 / 歧义引导）")
    lines.append("")
    for tag in protocol.tags:
        lines.append("### %s · %s（版本 %s）" % (tag.id, tag.name, tag.version))
        lines.append("")
        lines.append("**定义**：%s" % tag.definition)
        lines.append("")
        lines.append("**正例**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["#", "文本", "来源", "定位", "说明"],
            [[idx, ex.text, ex.source, ex.locator, ex.note]
             for idx, ex in enumerate(tag.positive_examples)],
        ))
        lines.append("**反例**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["#", "文本", "来源", "定位", "说明"],
            [[idx, ex.text, ex.source, ex.locator, ex.note]
             for idx, ex in enumerate(tag.negative_examples)],
        ))
        lines.append("**边界规则**：")
        lines.append("")
        lines.append(io.markdown_table(
            ["规则 ID", "规则文本", "覆盖类别"],
            [[r.rule_id, r.text, ", ".join(r.covers) or "（未声明）"]
             for r in tag.boundary_rules],
        ))
        lines.append("**歧义引导**：%s" % (tag.ambiguity_guide or "（未填写）"))
        lines.append("")
        lines.append("**关系**：父标签 = %s；互斥标签 = %s。" % (
            tag.parent or "（顶层）",
            ", ".join(tag.mutually_exclusive_with) or "（无）"))
        lines.append("")

    lines.append("## 3. 歧义处理流程（触发条件 → 裁决人 → 裁决依据 → 归档）")
    lines.append("")
    flow = protocol.ambiguity_flow
    lines.append("**触发条件**：")
    lines.append("")
    for idx, condition in enumerate(flow.trigger_conditions, 1):
        lines.append("%d. %s" % (idx, condition))
    lines.append("")
    lines.append("**裁决人**：%s" % (flow.adjudicator or "（未填写）"))
    lines.append("")
    lines.append("**裁决依据**：")
    lines.append("")
    for idx, basis in enumerate(flow.adjudication_basis, 1):
        lines.append("%d. %s" % (idx, basis))
    lines.append("")
    lines.append("**归档方式**：%s" % (flow.archive or "（未填写）"))
    lines.append("")
    lines.append("**状态机**：初始态 `%s` → 终态 `%s`；状态列表：%s。" % (
        flow.initial_state, flow.terminal_state, ", ".join(flow.states)))
    lines.append("")
    lines.append(io.markdown_table(
        ["状态", "允许的后继状态"],
        [[state, ", ".join(sorted(AMBIGUITY_TRANSITIONS.get(state, ())))
          or "（终态，拒绝一切动作）"]
         for state in flow.states],
    ))
    lines.append("程序对一条歧义案例做了一次真实流转验证：")
    lines.append("")
    lines.append(io.markdown_table(
        ["步", "从", "到", "执行角色", "裁决依据条目数", "证据引用"],
        [[idx, rec["from"], rec["to"], rec["actor"],
          len(rec["basis"]), rec["evidence_ref"] or "（无）"]
         for idx, rec in enumerate(transitions, 1)],
    ))
    lines.append("案例 ID `%s` 终态状态为 `%s`；终态再次请求推进被拒：%s。" % (
        case.case_id, case.current_state,
        "是（terminal_state_rejects_action）" if terminal_rejected else "否"))
    lines.append("")
    lines.append("> 程序只把流程成文并验证状态机闭环，不代替裁决人作实质判断。")
    lines.append("")

    lines.append("## 4. 标签四要素完整性校验")
    lines.append("")
    error_rows = [i for i in issues if i.severity == "error"]
    warning_rows = [i for i in issues if i.severity == "warning"]
    lines.append("- 错误：%d；警告：%d" % (len(error_rows), len(warning_rows)))
    lines.append("- 四要素完整度得分：%.4f" % float(metrics.get("completeness", 0.0)))
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "位置", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无结构校验问题。")
        lines.append("")

    lines.append("## 5. 正例与反例冲突检测（含规范化后比对）")
    lines.append("")
    lines.append("比对口径：NFKC + 小写 + 空白折叠的规范化相等；"
                 "去标点仅留字母数字/汉字的激进规范化相等；"
                 "以及编辑距离近似重复（阈值 %.2f，仅警告）。" %
                 float(config["near_duplicate_threshold"]))
    lines.append("")
    lines.append("- 冲突记录数：%d（其中硬冲突 %d）" % (
        len(conflicts),
        sum(1 for c in conflicts if c.severity == "error")))
    lines.append("")
    if conflicts:
        lines.append(io.markdown_table(
            ["标签", "正例#", "反例#", "规范化文本", "判定依据", "级别"],
            [[c.tag_id, c.pos_index, c.neg_index, c.normalized,
              ", ".join(c.reasons), c.severity] for c in conflicts],
        ))
    else:
        lines.append("未发现同一文本同时作为正例与反例的情形。")
        lines.append("")

    lines.append("## 6. 边界规则覆盖率与空规则检测")
    lines.append("")
    lines.append("- 标签级覆盖率：%.4f（有非空边界规则的标签 / 全部标签）" %
                 boundary.tag_coverage)
    lines.append("- 类别覆盖率：%.4f（被覆盖类别 %d / 总类别 %d）" % (
        boundary.category_coverage, len(boundary.covered_categories),
        boundary.total_categories))
    lines.append("- 覆盖类别：%s" % (", ".join(boundary.covered_categories) or "（无）"))
    lines.append("- 类别枚举：%s" % ", ".join(config["boundary_categories"]))
    lines.append("- 空规则数：%d" % len(boundary.empty_rules))
    lines.append("")
    lines.append(io.markdown_table(
        ["标签", "规则总数", "非空规则", "是否有规则", "覆盖类别"],
        [[p["tag_id"], p["total_rules"], p["nonempty_rules"],
          "是" if p["has_rule"] else "否", ", ".join(p["covers"]) or "（无）"]
         for p in boundary.per_tag],
    ))
    if boundary.empty_rules:
        lines.append(io.markdown_table(
            ["标签", "空规则 ID"],
            [[e["tag_id"], e["rule_id"]] for e in boundary.empty_rules],
        ))

    lines.append("## 7. 标签互斥 / 层级关系与冲突图")
    lines.append("")
    lines.append("- 节点数：%d；互斥边：%d；层级边：%d；连通分量：%d" % (
        len(graph.nodes), len(graph.mutual_edges),
        len(graph.hierarchy_edges), len(graph.components)))
    lines.append("- 层级环：%d；互斥不对称：%d；祖先-互斥冲突：%d；"
                 "未知目标：%d；自父节点：%d" % (
                     len(graph.cycles), len(graph.asymmetries),
                     len(graph.hierarchy_conflicts), len(graph.unknown_targets),
                     len(graph.self_parents)))
    lines.append("")
    lines.append(io.markdown_table(
        ["边类型", "源", "目标"],
        [["互斥", a, b] for a, b in graph.mutual_edges]
        + [["层级", a, b] for a, b in graph.hierarchy_edges],
    ))
    lines.append("连通分量：%s。" % "；".join(
        "{" + ", ".join(c) + "}" for c in graph.components))

    lines.append("## 8. 示例来源定位与可追溯性")
    lines.append("")
    lines.append("- 示例总数：%d；可追溯：%d；缺失：%d；覆盖率：%.4f" % (
        provenance.total, provenance.total - len(provenance.missing),
        len(provenance.missing), provenance.coverage))
    lines.append("- provenance_key = SHA-256(source|locator|规范化文本) 前 %d 位" %
                 int(config["provenance_key_length"]))
    lines.append("")
    lines.append(io.markdown_table(
        ["标签", "类别", "#", "来源", "定位", "有效", "追溯键"],
        [[r["tag_id"], r["kind"], r["index"], r["source"], r["locator"],
          "是" if r["valid"] else "否",
          str(r["provenance_key"])[:int(config["provenance_key_length"])]]
         for r in provenance.rows],
    ))

    lines.append("## 9. 协议指纹与版本号")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["原始版本号", version_info.get("raw", "")],
         ["归一化版本号", version_info.get("normalized", "")],
         ["解析 (major, minor, patch)", str(version_info.get("parsed", ""))],
         ["协议指纹", fingerprint],
         ["指纹口径", "规范化协议内容 → sort_keys JSON → SHA-256"],
         ["版本比较基准", "vMAJOR.MINOR.PATCH，支持 bump major/minor/patch"]],
    ))

    lines.append("## 10. 程序化验收断言")
    lines.append("")
    if checks:
        lines.append(io.markdown_table(
            ["断言", "通过", "依据", "证据文件"],
            [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
             for c in checks],
        ))
    else:
        lines.append("断言明细见 031_verification.json。")
        lines.append("")

    lines.append("## 11. 口径与边界说明")
    lines.append("")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，"
                 "产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求研究者录入 inputs/；缺输入时步骤被阻塞，"
                 "程序不生成任何替代内容。")
    lines.append("- 四要素完整性、正反例冲突、边界覆盖、状态机、冲突图、"
                 "来源定位、指纹均为本地可复算的结构校验，不代表外部事实已查证。")
    lines.append("- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 7. 内嵌确定性自测（≥40 用例，含已知参考值；不依赖外部文件/网络）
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
    """不依赖外部文件的确定性测试，覆盖本模块全部关键函数与数据模型。"""
    cases: list[dict[str, Any]] = []

    # 样例构造放在本函数内部，使源码正文不含任何合成科研数据。
    def sample_flow() -> AmbiguityFlow:
        return AmbiguityFlow(
            trigger_conditions=["标注者对归属存疑", "命中两个互斥标签"],
            adjudicator="第二标注员",
            adjudication_basis=["标签定义", "边界规则", "既有正例与反例"],
            archive="写入分歧案例台账并关联协议指纹",
            states=["detected", "clarifying", "adjudicating", "archived"],
            initial_state="detected",
            terminal_state="archived",
        )

    def sample_tags() -> list[TagDefinition]:
        def ex(text: str, src: str, loc: str) -> Example:
            return Example(text=text, source=src, locator=loc, note="合成样例")

        def rule(rid: str, text: str, covers: list[str]) -> BoundaryRule:
            return BoundaryRule(rule_id=rid, text=text, covers=covers)

        t1 = TagDefinition(
            id="T01", name="claim",
            definition="句子中可被证据支持或反驳的实质性主张",
            positive_examples=[ex("本方法达到较高准确率", "corpusA", "corpusA:p.12"),
                               ex("扩大样本降低估计方差", "corpusA", "corpusA:s003")],
            negative_examples=[ex("本节介绍相关工作", "corpusA", "corpusA:s004"),
                               ex("实验在一台工作站完成", "corpusB", "corpusB:L45")],
            boundary_rules=[rule("B01", "复述他人观点归 background", ["scope", "overlap"]),
                            rule("B02", "致谢不算本类", ["exception"]),
                            rule("B03", "跨领域历史归本类", ["temporal"])],
            ambiguity_guide="存疑查 B01", version="v1.0.0",
            parent="", mutually_exclusive_with=["T02"])
        t2 = TagDefinition(
            id="T02", name="background",
            definition="介绍领域现状或通用常识且不构成新主张的陈述",
            positive_examples=[ex("该方向近年受到关注", "corpusA", "corpusA:p.3"),
                               ex("传统方法依赖人工特征", "corpusB", "corpusB:para7")],
            negative_examples=[ex("我们证明估计量一致", "corpusA", "corpusA:s005"),
                               ex("A 组均值比 B 组高", "corpusC", "corpusC:p.8")],
            boundary_rules=[rule("B04", "含新判断改判 claim", ["overlap", "exception"]),
                            rule("B05", "术语解释归本类", ["scope"])],
            ambiguity_guide="存疑查 B04", version="v1.0.0",
            parent="", mutually_exclusive_with=["T01"])
        t3 = TagDefinition(
            id="T03", name="claim_quant",
            definition="包含具体数值或量级比较结果的 claim 子类",
            positive_examples=[ex("提升 12 个百分点", "corpusA", "corpusA:p.14"),
                               ex("阈值设为 0.05", "corpusC", "corpusC:s011")],
            negative_examples=[ex("该方法有一定优势", "corpusB", "corpusB:L46")],
            boundary_rules=[rule("B07", "须含可解析数值", ["scope", "overlap"]),
                            rule("B09", "仅编号不算", ["exception"])],
            ambiguity_guide="存疑查 B07", version="v1.0.0",
            parent="T01", mutually_exclusive_with=["T04"])
        t4 = TagDefinition(
            id="T04", name="claim_qual",
            definition="仅作性质或方向判断而不含具体数值的子类",
            positive_examples=[ex("收敛速度优于对照", "corpusA", "corpusA:p.16")],
            negative_examples=[ex("从 0.80 提升到 0.91", "corpusA", "corpusA:p.17")],
            boundary_rules=[rule("B10", "无数值的方向判断", ["scope", "overlap"]),
                            rule("B12", "跨段定性总结", ["temporal"])],
            ambiguity_guide="存疑查 B10", version="v1.0.0",
            parent="T01", mutually_exclusive_with=["T03"])
        return [t1, t2, t3, t4]

    def sample_protocol() -> AnnotationProtocol:
        return AnnotationProtocol(
            version="v1.0.0", title="合成自检手册",
            annotation_target="论文句子功能类型",
            tags=sample_tags(),
            ambiguity_flow=sample_flow(),
            data_origin="SYNTHETIC_SELFTEST",
            notice=SELFTEST_NOTICE,
        )

    cfg = resolve_config({})
    tags = sample_tags()
    proto = sample_protocol()
    flow = sample_flow()

    # --- 规格一致性 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("spec_acceptance_nonempty",
                       bool(spec_of(STEP_NUM).acceptance.strip()), True))
    cases.append(_case("required_tag_fields_len", len(REQUIRED_TAG_FIELDS), 8))
    cases.append(_case("four_elements_len", len(FOUR_ELEMENTS), 4))

    # --- 文本规范化 / 编辑距离 / Jaro-Winkler 已知参考值 ---
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity_kitten",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaro_identical", jaro_similarity("abc", "abc"), 1.0))
    cases.append(_case("jaro_empty_both", jaro_similarity("", ""), 1.0))
    cases.append(_case("jaro_winkler_martha",
                       jaro_winkler("MARTHA", "MARHTA"),
                       0.9611111111111111, tolerance=1e-9))
    cases.append(_case("jaro_winkler_ge_jaro",
                       jaro_winkler("MARTHA", "MARHTA") >=
                       jaro_similarity("MARTHA", "MARHTA"), True))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("nfkc_fullwidth", normalize_example_text("ＡＢＣ"), "abc"))
    cases.append(_case("whitespace_collapse",
                       normalize_example_text("  A   B  "), "a b"))
    cases.append(_case("canonical_punct_equal",
                       canonical_example_text("X，Y！"),
                       canonical_example_text("x y")))
    cases.append(_case("canonical_diff",
                       canonical_example_text("alpha") !=
                       canonical_example_text("beta"), True))
    cases.append(_case("canonical_keeps_cjk",
                       canonical_example_text("中文 Label"),
                       "中文label"))

    # --- SHA-256 已知参考值 ---
    cases.append(_case("sha256_empty", sha256_hex(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_abc", sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))

    # --- 分位数 / 并查集 ---
    cases.append(_case("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_min", percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_max", percentile([1, 2, 3, 4], 1.0), 4.0))
    ds = DisjointSet(["a", "b", "c", "d"])
    ds.union("a", "b")
    ds.union("c", "d")
    cases.append(_case("disjoint_count_two", ds.count(), 2))
    ds.union("b", "c")
    cases.append(_case("disjoint_count_merged", ds.count(), 1))

    # --- 解析与版本 ---
    cases.append(_case("tag_id_valid", validate_tag_id("T01"), True))
    cases.append(_case("tag_id_invalid", validate_tag_id("1bad"), False))
    cases.append(_case("locator_valid_page", validate_locator("corpusA:p.12"), True))
    cases.append(_case("locator_valid_para", validate_locator("corpusB:para7"), True))
    cases.append(_case("locator_invalid", validate_locator("no-colon"), False))
    cases.append(_case("parse_version_v", parse_version("v1.2.3"), (1, 2, 3)))
    cases.append(_case("parse_version_plain", parse_version("1.0.0"), (1, 0, 0)))
    bad_version = False
    try:
        parse_version("1.2")
    except ProtocolSchemaError:
        bad_version = True
    cases.append(_case("parse_version_bad_raises", bad_version, True))
    cases.append(_case("compare_version_lt",
                       compare_version("v1.0.0", "v1.0.1"), -1))
    cases.append(_case("compare_version_gt",
                       compare_version("v2.0.0", "v1.9.9"), 1))
    cases.append(_case("compare_version_eq",
                       compare_version("v1.0.0", "1.0.0"), 0))
    cases.append(_case("bump_patch", bump_version("v1.0.0", "patch"), "v1.0.1"))
    cases.append(_case("bump_minor", bump_version("v1.0.0", "minor"), "v1.1.0"))
    cases.append(_case("bump_major", bump_version("v1.2.3", "major"), "v2.0.0"))
    cases.append(_case("normalize_version", normalize_version("1.2.3"), "v1.2.3"))

    # --- 配置解析 ---
    cases.append(_case("resolve_config_default",
                       resolve_config({})["min_definition_chars"], 10))
    cases.append(_case("resolve_config_override",
                       resolve_config({"min_definition_chars": 20})["min_definition_chars"],
                       20))
    cases.append(_case("resolve_config_clamp",
                       resolve_config({"min_positive_examples": 0})["min_positive_examples"],
                       1))
    cases.append(_case("resolve_config_categories",
                       resolve_config({})["boundary_categories"],
                       BOUNDARY_CATEGORIES))

    # --- 状态机路径 ---
    cases.append(_case("flow_shortest_path_len", len(flow_shortest_path(flow)), 4))
    cases.append(_case("flow_shortest_path_terminal",
                       flow_shortest_path(flow)[-1], "archived"))
    cases.append(_case("flow_reachable_true", flow_reachable(flow), True))
    unreachable = AmbiguityFlow(
        trigger_conditions=["x"], adjudicator="y", adjudication_basis=["z"],
        archive="a", states=["detected", "archived"],
        initial_state="archived", terminal_state="detected")
    cases.append(_case("flow_reachable_false", flow_reachable(unreachable), False))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_example",
                       Example.from_dict(tags[0].positive_examples[0].to_dict()).to_dict(),
                       tags[0].positive_examples[0].to_dict()))
    cases.append(_case("roundtrip_boundary_rule",
                       BoundaryRule.from_dict(tags[0].boundary_rules[0].to_dict()).to_dict(),
                       tags[0].boundary_rules[0].to_dict()))
    cases.append(_case("roundtrip_tag",
                       TagDefinition.from_dict(tags[0].to_dict()).to_dict(),
                       tags[0].to_dict()))
    cases.append(_case("roundtrip_ambiguity_flow",
                       AmbiguityFlow.from_dict(flow.to_dict()).to_dict(),
                       flow.to_dict()))
    cases.append(_case("roundtrip_protocol",
                       AnnotationProtocol.from_dict(proto.to_dict()).to_dict(),
                       proto.to_dict()))
    issue = SchemaIssue("error", "T01.definition", "定义过短")
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    conflict = ConflictRecord("T01", "claim", 0, 1, "a", "a", "a",
                              ["normalized_equal"], "error")
    cases.append(_case("roundtrip_conflict_record",
                       ConflictRecord.from_dict(conflict.to_dict()).to_dict(),
                       conflict.to_dict()))
    boundary = analyze_boundary_rules(tags, cfg)
    cases.append(_case("roundtrip_boundary_coverage",
                       BoundaryCoverage.from_dict(boundary.to_dict()).to_dict(),
                       boundary.to_dict()))
    graph = build_relation_graph(tags)
    cases.append(_case("roundtrip_relation_graph",
                       RelationGraph.from_dict(graph.to_dict()).to_dict(),
                       graph.to_dict()))
    provenance = analyze_example_provenance(tags)
    cases.append(_case("roundtrip_provenance_report",
                       ProvenanceReport.from_dict(provenance.to_dict()).to_dict(),
                       provenance.to_dict()))
    case_obj, _, _ = build_ambiguity_case(flow)
    cases.append(_case("roundtrip_ambiguity_case",
                       AmbiguityCase.from_dict(case_obj.to_dict()).to_dict(),
                       case_obj.to_dict()))

    # --- 标签四要素校验 ---
    cases.append(_case("tag_elements_good_no_error",
                       [i.severity for i in validate_tag_elements(tags[0], cfg)
                        if i.severity == "error"], []))
    empty_tag = TagDefinition(id="T09", name="empty", definition="",
                              positive_examples=[], negative_examples=[],
                              boundary_rules=[], ambiguity_guide="g",
                              version="v1.0.0")
    empty_errors = [i for i in validate_tag_elements(empty_tag, cfg)
                    if i.severity == "error"]
    cases.append(_case("tag_elements_all_missing_count", len(empty_errors), 4))
    no_def = TagDefinition.from_dict(tags[0].to_dict())
    no_def.definition = ""
    cases.append(_case("tag_elements_missing_definition",
                       any(i.severity == "error" and i.path.endswith("definition")
                           for i in validate_tag_elements(no_def, cfg)), True))
    no_pos = TagDefinition.from_dict(tags[0].to_dict())
    no_pos.positive_examples = []
    cases.append(_case("tag_elements_missing_positive",
                       any(i.severity == "error" and "positive" in i.path
                           for i in validate_tag_elements(no_pos, cfg)), True))
    no_neg = TagDefinition.from_dict(tags[0].to_dict())
    no_neg.negative_examples = []
    cases.append(_case("tag_elements_missing_negative",
                       any(i.severity == "error" and "negative" in i.path
                           for i in validate_tag_elements(no_neg, cfg)), True))
    no_bound = TagDefinition.from_dict(tags[0].to_dict())
    no_bound.boundary_rules = []
    cases.append(_case("tag_elements_missing_boundary",
                       any(i.severity == "error" and "boundary" in i.path
                           for i in validate_tag_elements(no_bound, cfg)), True))
    duplicate_ids = [tags[0], TagDefinition.from_dict(tags[0].to_dict())]
    cases.append(_case("all_tag_elements_duplicate_id",
                       any(i.severity == "error" and "重复" in i.message
                           for i in validate_all_tag_elements(duplicate_ids, cfg)), True))

    # --- 正例/反例冲突检测（含规范化后比对）---
    def conflict_tag(pos: str, neg: str) -> TagDefinition:
        return TagDefinition(
            id="TC", name="conflict", definition="用于冲突检测的合成标签定义",
            positive_examples=[Example(text=pos, source="s", locator="s:p.1")],
            negative_examples=[Example(text=neg, source="s", locator="s:p.1")],
            boundary_rules=[BoundaryRule("B", "r", ["scope"])],
            ambiguity_guide="g", version="v1.0.0")

    cases.append(_case("conflict_exact",
                       len(detect_example_conflicts([conflict_tag("A", "A")], cfg)), 1))
    cases.append(_case("conflict_after_normalization",
                       len(detect_example_conflicts([conflict_tag("Ａ Ｂ", "a b")], cfg)), 1))
    cases.append(_case("conflict_after_canonical",
                       len(detect_example_conflicts([conflict_tag("X, Y!", "x y")], cfg)), 1))
    cases.append(_case("conflict_none",
                       len(detect_example_conflicts([conflict_tag("alpha", "beta")], cfg)), 0))
    hard_conflict = detect_example_conflicts([conflict_tag("A", "A")], cfg)[0]
    cases.append(_case("conflict_severity_error", hard_conflict.severity, "error"))
    cases.append(_case("conflict_reason_normalized",
                       "normalized_equal" in hard_conflict.reasons, True))

    # --- 边界规则覆盖率与空规则 ---
    cases.append(_case("boundary_tag_coverage_full", boundary.tag_coverage, 1.0,
                       tolerance=1e-12))
    cases.append(_case("boundary_category_coverage_full",
                       boundary.category_coverage, 1.0, tolerance=1e-12))
    cases.append(_case("boundary_no_empty_rules", len(boundary.empty_rules), 0))
    empty_rule_tag = TagDefinition.from_dict(tags[0].to_dict())
    empty_rule_tag.boundary_rules = [
        BoundaryRule("B00", "", ["scope"]),
        BoundaryRule("B01", "有效规则", ["temporal"])]
    empty_boundary = analyze_boundary_rules([empty_rule_tag], cfg)
    cases.append(_case("boundary_empty_rule_detected",
                       len(empty_boundary.empty_rules), 1))
    single_cat = analyze_boundary_rules(
        [TagDefinition(id="T1", name="n", definition="足够长的定义文本",
                       positive_examples=[Example("a")],
                       negative_examples=[Example("b")],
                       boundary_rules=[BoundaryRule("B", "r", ["scope"])])], cfg)
    cases.append(_case("boundary_category_partial",
                       single_cat.category_coverage, 0.25, tolerance=1e-12))

    # --- 歧义流程与状态机终态拒动作 ---
    cases.append(_case("ambiguity_flow_valid_no_error",
                       len([i for i in validate_ambiguity_flow(flow)
                            if i.severity == "error"]), 0))
    no_adjudicator = AmbiguityFlow.from_dict(flow.to_dict())
    no_adjudicator.adjudicator = ""
    cases.append(_case("ambiguity_flow_missing_adjudicator",
                       len([i for i in validate_ambiguity_flow(no_adjudicator)
                            if i.severity == "error"]) >= 1, True))
    bad_terminal = AmbiguityFlow.from_dict(flow.to_dict())
    bad_terminal.terminal_state = "clarifying"
    cases.append(_case("ambiguity_flow_terminal_has_outgoing",
                       len([i for i in validate_ambiguity_flow(bad_terminal)
                            if i.severity == "error"]) >= 1, True))
    built_case, rejected, transitions = build_ambiguity_case(flow)
    cases.append(_case("ambiguity_terminal_rejects_action", rejected, True))
    cases.append(_case("ambiguity_case_final_state",
                       built_case.current_state, "archived"))
    cases.append(_case("ambiguity_case_history_len",
                       len(built_case.history), 3))
    cases.append(_case("ambiguity_case_adjudicator_set",
                       built_case.adjudicator, "第二标注员"))
    accepted, reason = built_case.try_advance("detected", actor="标注者")
    cases.append(_case("ambiguity_try_advance_rejected", accepted, False))
    cases.append(_case("ambiguity_reject_reason_token",
                       TERMINAL_REJECT_TOKEN in reason, True))

    # --- 关系图 / 冲突图 ---
    cases.append(_case("relation_no_cycles", graph.cycles, []))
    cases.append(_case("relation_mutual_edges", len(graph.mutual_edges), 2))
    cases.append(_case("relation_hierarchy_edges", len(graph.hierarchy_edges), 2))
    cases.append(_case("relation_no_asymmetry", graph.asymmetries, []))
    cases.append(_case("relation_no_hierarchy_conflict",
                       graph.hierarchy_conflicts, []))
    cases.append(_case("relation_components", len(graph.components), 1))
    cycle_tags = [
        TagDefinition(id="X", name="x", definition="足够长的定义文本一",
                      positive_examples=[Example("a")],
                      negative_examples=[Example("b")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      parent="Y"),
        TagDefinition(id="Y", name="y", definition="足够长的定义文本二",
                      positive_examples=[Example("c")],
                      negative_examples=[Example("d")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      parent="X"),
    ]
    cases.append(_case("relation_cycle_detected",
                       len(build_relation_graph(cycle_tags).cycles) >= 1, True))
    asym_tags = [
        TagDefinition(id="A", name="a", definition="足够长的定义文本一",
                      positive_examples=[Example("a")],
                      negative_examples=[Example("b")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      mutually_exclusive_with=["B"]),
        TagDefinition(id="B", name="b", definition="足够长的定义文本二",
                      positive_examples=[Example("c")],
                      negative_examples=[Example("d")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      mutually_exclusive_with=[]),
    ]
    cases.append(_case("relation_asymmetry_detected",
                       len(build_relation_graph(asym_tags).asymmetries), 1))
    conflict_rel = [
        TagDefinition(id="A", name="a", definition="足够长的定义文本一",
                      positive_examples=[Example("a")],
                      negative_examples=[Example("b")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      mutually_exclusive_with=["B"]),
        TagDefinition(id="B", name="b", definition="足够长的定义文本二",
                      positive_examples=[Example("c")],
                      negative_examples=[Example("d")],
                      boundary_rules=[BoundaryRule("B", "r", ["scope"])],
                      parent="A", mutually_exclusive_with=["A"]),
    ]
    cases.append(_case("relation_hierarchy_mutual_conflict",
                       len(build_relation_graph(conflict_rel).hierarchy_conflicts), 1))

    # --- 来源定位 / 追溯键 ---
    cases.append(_case("provenance_all_traceable",
                       provenance.coverage, 1.0, tolerance=1e-12))
    cases.append(_case("provenance_total", provenance.total, 13))
    cases.append(_case("provenance_no_missing", provenance.missing, []))
    bad_loc = TagDefinition.from_dict(tags[0].to_dict())
    bad_loc.positive_examples[0].locator = "broken"
    bad_prov = analyze_example_provenance([bad_loc])
    cases.append(_case("provenance_missing_locator",
                       len(bad_prov.missing) >= 1, True))
    key_a = sha256_hex("s|s:p.1|" + canonical_example_text("A"))[:16]
    key_b = sha256_hex("s|s:p.1|" + canonical_example_text("A"))[:16]
    cases.append(_case("provenance_key_stable", key_a, key_b))

    # --- 协议指纹 / 版本 ---
    fp = protocol_fingerprint(proto)
    cases.append(_case("fingerprint_stable", protocol_fingerprint(proto), fp))
    cases.append(_case("fingerprint_len", len(fp), 64))
    changed = AnnotationProtocol.from_dict(proto.to_dict())
    changed.tags[0].definition = "改写后的定义内容用于验证指纹会变化"
    cases.append(_case("fingerprint_changes",
                       protocol_fingerprint(changed) != fp, True))
    cases.append(_case("fingerprint_hex_only",
                       bool(re.fullmatch(r"[0-9a-f]{64}", fp)), True))

    # --- 完整度得分 ---
    cases.append(_case("completeness_full",
                       completeness_score(tags, cfg), 1.0, tolerance=1e-12))
    cases.append(_case("completeness_zero",
                       completeness_score([], cfg), 0.0))
    cases.append(_case("completeness_partial",
                       completeness_score([no_def], cfg), 0.75, tolerance=1e-12))

    # --- 渲染 ---
    version_info = {"raw": proto.version,
                    "normalized": normalize_version(proto.version),
                    "parsed": list(parse_version(proto.version))}
    preview_checks: list[Check] = []
    md = render_markdown(
        proto, issues=[], conflicts=[], boundary=boundary, graph=graph,
        provenance=provenance, case=built_case, transitions=transitions,
        terminal_rejected=rejected, fingerprint=fp,
        version_info=version_info, checks=preview_checks, config=cfg,
        upstream_status={28: False, 29: False},
        metrics={"completeness": 1.0})
    cases.append(_case("render_markdown_has_fingerprint", fp in md, True))
    cases.append(_case("render_markdown_has_all_tags",
                       all(t.id in md and t.name in md for t in tags), True))
    cases.append(_case("render_markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    cases.append(_case("render_markdown_has_terminal_reject",
                       TERMINAL_REJECT_TOKEN in md, True))
    cases.append(_case("render_tag_rows_count", len(render_tag_rows(proto)), 4))
    cases.append(_case("render_example_rows_count",
                       len(render_example_rows(proto, provenance)), 13))
    cases.append(_case("render_relation_rows_nonempty",
                       len(render_relation_rows(graph)) > 0, True))
    cases.append(_case("render_protocol_json_fingerprint",
                       render_protocol_json(proto, fingerprint=fp,
                                            version_info=version_info,
                                            config=cfg, metrics={})
                       ["protocol_fingerprint"], fp))
    return cases


# ---------------------------------------------------------------------------
# 8. 步骤实现
# ---------------------------------------------------------------------------


class Step031(Step):
    """031 annotation_protocol_v1：把标注协议草稿结构化、校验、成文。"""

    SPEC_NUM = 31  # 与 steps_data.py 的 num=31 对应（审计按字面量校验）
    requires_human = False
    description = ("登记标注协议 v1，逐标签校验定义/正例/反例/边界规则四要素，"
                   "检测正例与反例冲突与边界覆盖，成文歧义处理流程状态机并渲染手册")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.protocol: AnnotationProtocol | None = None
        self.issues: list[SchemaIssue] = []
        self.conflicts: list[ConflictRecord] = []
        self.boundary: BoundaryCoverage | None = None
        self.graph: RelationGraph | None = None
        self.provenance: ProvenanceReport | None = None
        self.ambiguity_case: AmbiguityCase | None = None
        self.ambiguity_transitions: list[dict[str, Any]] = []
        self.terminal_rejected: bool = False
        self.fingerprint: str = ""
        self.version_info: dict[str, Any] = {}
        self.upstream_status: dict[int, bool] = {}
        self.upstream_notes: list[str] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {}

    def _load(self) -> None:
        self.protocol = load_protocol(self.ctx)
        self.config = effective_config(self.ctx)
        self.upstream_status, self.upstream_notes = probe_upstreams(self.ctx)

    def _analyze(self) -> None:
        assert self.protocol is not None
        assert self.boundary is None
        protocol = self.protocol
        cfg = self.config
        tags = protocol.tags
        flow = protocol.ambiguity_flow

        self.issues = list(validate_all_tag_elements(tags, cfg))
        self.issues.extend(validate_ambiguity_flow(flow))

        self.conflicts = detect_example_conflicts(tags, cfg)
        for conflict in self.conflicts:
            if conflict.severity == "error":
                self.issues.append(SchemaIssue(
                    "error", "conflict.%s" % conflict.tag_id,
                    "正例[%d]与反例[%d]规范化后冲突：%s" % (
                        conflict.pos_index, conflict.neg_index,
                        ", ".join(conflict.reasons))))

        self.boundary = analyze_boundary_rules(tags, cfg)
        for empty in self.boundary.empty_rules:
            self.issues.append(SchemaIssue(
                "error", "boundary.%s" % empty["tag_id"],
                "空边界规则 %s" % empty["rule_id"]))
        if self.boundary.category_coverage < 1.0:
            self.issues.append(SchemaIssue(
                "warning", "boundary.category_coverage",
                "边界类别覆盖率 %.4f 未达全覆盖" %
                self.boundary.category_coverage))

        self.graph = build_relation_graph(tags)
        for cycle in self.graph.cycles:
            self.issues.append(SchemaIssue(
                "error", "relation.cycle",
                "层级关系存在环：" + " -> ".join(cycle)))
        for a, b in self.graph.asymmetries:
            self.issues.append(SchemaIssue(
                "error", "relation.asymmetry",
                "互斥关系不对称：%s 声明互斥 %s 但对方未声明" % (a, b)))
        for a, b in self.graph.hierarchy_conflicts:
            self.issues.append(SchemaIssue(
                "error", "relation.hierarchy_conflict",
                "互斥与层级祖先冲突：%s / %s" % (a, b)))
        for a, b in self.graph.unknown_targets:
            self.issues.append(SchemaIssue(
                "error", "relation.unknown_target",
                "关系目标不存在：%s -> %s" % (a, b)))
        for node in self.graph.self_parents:
            self.issues.append(SchemaIssue(
                "error", "relation.self_parent",
                "标签 %s 的父标签为自身" % node))

        self.provenance = analyze_example_provenance(tags)
        for miss in self.provenance.missing:
            self.issues.append(SchemaIssue(
                "error", "provenance.%s" % miss["tag_id"],
                "示例 %s[%d] 缺有效来源定位" % (miss["kind"], miss["index"])))

        self.ambiguity_case, self.terminal_rejected, \
            self.ambiguity_transitions = build_ambiguity_case(flow)
        if not self.terminal_rejected:
            self.issues.append(SchemaIssue(
                "error", "ambiguity_flow.terminal",
                "终态未拒绝后续动作，状态机闭环失败"))

        self.fingerprint = protocol_fingerprint(protocol)
        try:
            parsed = parse_version(protocol.version)
            normalized = normalize_version(protocol.version)
            self.version_info = {
                "raw": protocol.version,
                "normalized": normalized,
                "parsed": list(parsed),
                "valid": True,
            }
        except ProtocolSchemaError:
            self.version_info = {
                "raw": protocol.version,
                "normalized": protocol.version,
                "parsed": [],
                "valid": False,
            }
            self.issues.append(SchemaIssue(
                "warning", "version",
                "主版本号不符合 vMAJOR.MINOR.PATCH：%r" % protocol.version))

    def _validate(self) -> None:
        errors = [i for i in self.issues if i.severity == "error"]
        if errors:
            raise ProtocolSchemaError(
                "输入材料不满足 031 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in errors[:16]))

    def _metrics(self) -> dict[str, Any]:
        assert self.protocol is not None
        assert self.boundary is not None
        assert self.graph is not None
        assert self.provenance is not None
        protocol = self.protocol
        return {
            "tag_count": len(protocol.tags),
            "example_count": sum(len(t.positive_examples) + len(t.negative_examples)
                                 for t in protocol.tags),
            "boundary_rule_count": sum(len(t.boundary_rules) for t in protocol.tags),
            "completeness": completeness_score(protocol.tags, self.config),
            "conflict_count": len(self.conflicts),
            "hard_conflict_count": sum(1 for c in self.conflicts
                                       if c.severity == "error"),
            "boundary_tag_coverage": self.boundary.tag_coverage,
            "boundary_category_coverage": self.boundary.category_coverage,
            "empty_boundary_rules": len(self.boundary.empty_rules),
            "relation_mutual_edges": len(self.graph.mutual_edges),
            "relation_hierarchy_edges": len(self.graph.hierarchy_edges),
            "relation_cycles": len(self.graph.cycles),
            "relation_components": len(self.graph.components),
            "provenance_coverage": self.provenance.coverage,
            "provenance_missing": len(self.provenance.missing),
            "ambiguity_terminal_rejected": self.terminal_rejected,
            "ambiguity_transitions": len(self.ambiguity_transitions),
            "protocol_fingerprint": self.fingerprint,
            "version": self.version_info.get("normalized", ""),
            "schema_errors": sum(1 for i in self.issues if i.severity == "error"),
            "schema_warnings": sum(1 for i in self.issues
                                   if i.severity == "warning"),
            "self_test_passed": sum(1 for c in self.selftest_results
                                    if c["passed"]),
            "self_test_total": len(self.selftest_results),
            "upstream_028_available": bool(self.upstream_status.get(28)),
            "upstream_029_available": bool(self.upstream_status.get(29)),
            "upstream_notes": list(self.upstream_notes),
            "data_origin": protocol.data_origin,
        }

    def _write(self) -> list[Path]:
        assert self.protocol is not None
        assert self.boundary is not None
        assert self.graph is not None
        assert self.provenance is not None
        assert self.ambiguity_case is not None
        store = self.store
        protocol = self.protocol
        self.selftest_results = self_test()
        self.metrics = self._metrics()
        written: list[Path] = []

        written.append(store.write_json(
            ARTIFACT_JSON,
            render_protocol_json(protocol, fingerprint=self.fingerprint,
                                 version_info=self.version_info,
                                 config=self.config, metrics=self.metrics)))
        written.append(store.write_csv(
            ARTIFACT_TAGS_CSV, render_tag_rows(protocol),
            fieldnames=["tag_id", "name", "definition_chars", "positive_count",
                        "negative_count", "boundary_count", "boundary_nonempty",
                        "ambiguity_guide", "version", "parent",
                        "mutually_exclusive_with", "definition"]))
        written.append(store.write_csv(
            ARTIFACT_EXAMPLES_CSV,
            render_example_rows(protocol, self.provenance),
            fieldnames=["tag_id", "kind", "index", "text", "source", "locator",
                        "note", "valid", "provenance_key"]))
        written.append(store.write_jsonl(
            ARTIFACT_RELATIONS_JSONL, render_relation_rows(self.graph)))
        written.append(store.write_json(ARTIFACT_CONFLICTS_JSON, {
            "count": len(self.conflicts),
            "hard_conflict_count": self.metrics["hard_conflict_count"],
            "normalized_comparison": {
                "normalize": "NFKC + lowercase + whitespace fold",
                "canonical": "letters/digits/CJK only, punctuation removed",
                "near_duplicate_threshold": self.config["near_duplicate_threshold"],
            },
            "conflicts": [c.to_dict() for c in self.conflicts],
        }))
        written.append(store.write_json(ARTIFACT_BOUNDARY_JSON,
                                        self.boundary.to_dict()))
        written.append(store.write_json(ARTIFACT_AMBIGUITY_JSON, {
            "case": self.ambiguity_case.to_dict(),
            "transitions": list(self.ambiguity_transitions),
            "terminal_rejected": self.terminal_rejected,
            "state_graph": {k: sorted(v) for k, v in
                            AMBIGUITY_TRANSITIONS.items()},
        }))
        written.append(store.write_json(ARTIFACT_PROVENANCE_JSON,
                                        self.provenance.to_dict()))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        verification_payload = {
            "generated_at": io.utc_now_iso(),
            "schema_issues": [i.to_dict() for i in self.issues],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "boundary_coverage": self.boundary.to_dict(),
            "relation_graph": self.graph.to_dict(),
            "provenance": self.provenance.to_dict(),
            "ambiguity_case": self.ambiguity_case.to_dict(),
            "ambiguity_transitions": list(self.ambiguity_transitions),
            "terminal_rejected": self.terminal_rejected,
            "protocol_fingerprint": self.fingerprint,
            "version_info": dict(self.version_info),
            "upstream_status": {str(k): bool(v) for k, v in
                                self.upstream_status.items()},
            "upstream_notes": list(self.upstream_notes),
            "config": {k: (list(v) if isinstance(v, tuple) else v)
                       for k, v in self.config.items()},
            "self_test": {
                "total": len(self.selftest_results),
                "passed": sum(1 for c in self.selftest_results if c["passed"]),
            },
            "data_origin": protocol.data_origin,
        }
        written.append(store.write_json(ARTIFACT_VERIFICATION,
                                        verification_payload))

        # 两遍渲染：草稿已含全部标签/指纹/验收标准，用它重算 checks，
        # 再写含断言表的最终报告，使报告内展示状态与最终 acceptance 一致。
        main_rel = self.spec.artifact_rel
        draft = render_markdown(
            protocol, issues=self.issues, conflicts=self.conflicts,
            boundary=self.boundary, graph=self.graph,
            provenance=self.provenance, case=self.ambiguity_case,
            transitions=self.ambiguity_transitions,
            terminal_rejected=self.terminal_rejected,
            fingerprint=self.fingerprint, version_info=self.version_info,
            checks=[], config=self.config,
            upstream_status=self.upstream_status, metrics=self.metrics)
        final_checks = self._checks(report_text=draft)
        report = render_markdown(
            protocol, issues=self.issues, conflicts=self.conflicts,
            boundary=self.boundary, graph=self.graph,
            provenance=self.provenance, case=self.ambiguity_case,
            transitions=self.ambiguity_transitions,
            terminal_rejected=self.terminal_rejected,
            fingerprint=self.fingerprint, version_info=self.version_info,
            checks=final_checks, config=self.config,
            upstream_status=self.upstream_status, metrics=self.metrics)
        written.append(store.write_text(main_rel, report))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=list(UPSTREAM_NUMS))
        self._load()
        self._analyze()
        self._validate()
        written = self._write()
        assert self.protocol is not None
        return self.ctx.result(
            artifacts=written,
            metrics=self.metrics,
            note=("标签定义/正例/反例/边界规则/歧义流程均来自输入材料；"
                  "程序只做四要素校验、正反例冲突检测、边界覆盖、状态机、"
                  "冲突图、来源定位、指纹与多格式渲染，不代写研究内容"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 031 验收标准逐条转成基于产物/真实复算的断言（≥10 条）。"""
        protocol = self.protocol
        checks: list[Check] = []
        if protocol is None or self.boundary is None or self.graph is None \
                or self.provenance is None or self.ambiguity_case is None:
            return [Check("analysis_ready", False, "分析对象尚未构造")]
        if report_text is None:
            try:
                report_text = self.store.read_text(self.spec.artifact_rel)
            except (FileNotFoundError, OSError):
                report_text = ""
        tags = protocol.tags
        cfg = self.config

        checks.append(Check(
            "every_tag_has_definition",
            bool(tags) and all(len(str(t.definition).strip()) >=
                               int(cfg["min_definition_chars"]) for t in tags),
            "标签数 %d，定义字数 %s" % (
                len(tags), [len(str(t.definition).strip()) for t in tags]),
            ARTIFACT_JSON))
        checks.append(Check(
            "every_tag_has_positive_examples",
            bool(tags) and all(len([e for e in t.positive_examples
                                    if str(e.text).strip()]) >=
                               int(cfg["min_positive_examples"]) for t in tags),
            "每个标签均有非空正例", ARTIFACT_JSON))
        checks.append(Check(
            "every_tag_has_negative_examples",
            bool(tags) and all(len([e for e in t.negative_examples
                                    if str(e.text).strip()]) >=
                               int(cfg["min_negative_examples"]) for t in tags),
            "每个标签均有非空反例", ARTIFACT_JSON))
        checks.append(Check(
            "every_tag_has_boundary_rules",
            bool(tags) and all(len([r for r in t.boundary_rules
                                    if str(r.text).strip()]) >=
                               int(cfg["min_boundary_rules"]) for t in tags),
            "每个标签均有非空边界规则", ARTIFACT_JSON))
        four_issues = validate_all_tag_elements(tags, cfg)
        four_errors = [i for i in four_issues if i.severity == "error"]
        checks.append(Check(
            "four_elements_complete_no_gap",
            not four_errors,
            "四要素缺失/非法 %d 条（缺任一即不合格）" % len(four_errors),
            ARTIFACT_VERIFICATION))
        hard_conflicts = [c for c in self.conflicts if c.severity == "error"]
        checks.append(Check(
            "no_positive_negative_conflict",
            not hard_conflicts,
            "正例/反例硬冲突 %d 条（含规范化与激进规范化比对）" %
            len(hard_conflicts), ARTIFACT_CONFLICTS_JSON))
        checks.append(Check(
            "boundary_tag_coverage_full",
            abs(self.boundary.tag_coverage - 1.0) < 1e-9,
            "标签级边界覆盖率 %.4f" % self.boundary.tag_coverage,
            ARTIFACT_BOUNDARY_JSON))
        checks.append(Check(
            "no_empty_boundary_rules",
            not self.boundary.empty_rules,
            "空边界规则 %d 条" % len(self.boundary.empty_rules),
            ARTIFACT_BOUNDARY_JSON))
        flow = protocol.ambiguity_flow
        flow_valid = (bool(flow.trigger_conditions) and
                      bool(str(flow.adjudicator).strip()) and
                      bool(flow.adjudication_basis) and
                      bool(str(flow.archive).strip()) and
                      not [i for i in validate_ambiguity_flow(flow)
                           if i.severity == "error"])
        checks.append(Check(
            "ambiguity_flow_four_parts_documented",
            flow_valid,
            "触发条件/裁决人/裁决依据/归档四要素齐全且状态机合法",
            ARTIFACT_MD))
        checks.append(Check(
            "ambiguity_terminal_rejects_action",
            self.terminal_rejected and
            self.ambiguity_case.current_state == flow.terminal_state,
            "终态 %s 再次推进被拒=%s" % (
                self.ambiguity_case.current_state, self.terminal_rejected),
            ARTIFACT_AMBIGUITY_JSON))
        checks.append(Check(
            "relation_graph_no_cycles",
            not self.graph.cycles,
            "层级环 %d 个" % len(self.graph.cycles), ARTIFACT_RELATIONS_JSONL))
        checks.append(Check(
            "mutual_exclusion_symmetric",
            not self.graph.asymmetries,
            "互斥不对称 %d 条" % len(self.graph.asymmetries),
            ARTIFACT_RELATIONS_JSONL))
        checks.append(Check(
            "no_hierarchy_mutual_conflict",
            not self.graph.hierarchy_conflicts and
            not self.graph.unknown_targets and not self.graph.self_parents,
            "祖先-互斥冲突/未知目标/自父节点合计 %d" % (
                len(self.graph.hierarchy_conflicts) +
                len(self.graph.unknown_targets) + len(self.graph.self_parents)),
            ARTIFACT_RELATIONS_JSONL))
        checks.append(Check(
            "example_provenance_traceable",
            self.provenance.total > 0 and not self.provenance.missing and
            abs(self.provenance.coverage - 1.0) < 1e-9,
            "可追溯示例 %d/%d" % (
                self.provenance.total - len(self.provenance.missing),
                self.provenance.total), ARTIFACT_PROVENANCE_JSON))
        recomputed = protocol_fingerprint(protocol)
        checks.append(Check(
            "protocol_fingerprint_consistent",
            bool(recomputed) and recomputed == self.fingerprint and
            len(self.fingerprint) == 64,
            "指纹复算一致且为 64 位 sha256 摘要", ARTIFACT_JSON))
        json_obj = self.store.read_json(ARTIFACT_JSON) \
            if self.store.exists(ARTIFACT_JSON) else {}
        checks.append(Check(
            "fingerprint_and_version_in_json",
            bool(json_obj) and
            json_obj.get("protocol_fingerprint") == self.fingerprint and
            json_obj.get("version_info", {}).get("valid") is True,
            "结构化 JSON 含指纹与合法版本号", ARTIFACT_JSON))
        checks.append(Check(
            "protocol_json_roundtrip",
            AnnotationProtocol.from_dict(protocol.to_dict()).to_dict() ==
            protocol.to_dict(),
            "协议及全部 dataclass JSON 往返一致", ARTIFACT_JSON))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results) and
            all(c["passed"] for c in self.selftest_results) and
            len(self.selftest_results) >= 40,
            "内嵌自测 %d/%d 通过" % (
                sum(1 for c in self.selftest_results if c["passed"]),
                len(self.selftest_results)), ARTIFACT_SELFTEST))
        checks.append(Check(
            "no_blocking_schema_errors",
            not [i for i in self.issues if i.severity == "error"],
            "schema 错误 %d 条" % self.metrics.get("schema_errors", 0),
            ARTIFACT_VERIFICATION))
        report_ok = bool(report_text) and all(
            t.id in report_text and t.name in report_text for t in tags)
        checks.append(Check(
            "report_contains_all_tags",
            report_ok, "Markdown 手册包含全部标签 ID 与名称", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_fingerprint_and_origin",
            bool(report_text) and self.fingerprint in report_text and
            protocol.data_origin in report_text,
            "报告声明协议指纹与数据血缘", ARTIFACT_MD))
        tag_csv_rows = io.read_csv(self.store.resolve(ARTIFACT_TAGS_CSV)) \
            if self.store.exists(ARTIFACT_TAGS_CSV) else []
        checks.append(Check(
            "tags_csv_row_count_matches",
            len(tag_csv_rows) == len(tags),
            "标签 CSV 行数 %d 应等于标签数 %d" % (
                len(tag_csv_rows), len(tags)), ARTIFACT_TAGS_CSV))
        example_csv_rows = io.read_csv(
            self.store.resolve(ARTIFACT_EXAMPLES_CSV)) \
            if self.store.exists(ARTIFACT_EXAMPLES_CSV) else []
        checks.append(Check(
            "examples_csv_row_count_matches",
            len(example_csv_rows) == self.provenance.total and
            bool(example_csv_rows),
            "示例 CSV 行数 %d 应等于示例数 %d" % (
                len(example_csv_rows), self.provenance.total),
            ARTIFACT_EXAMPLES_CSV))
        relation_rows = io.read_jsonl(
            self.store.resolve(ARTIFACT_RELATIONS_JSONL)) \
            if self.store.exists(ARTIFACT_RELATIONS_JSONL) else []
        checks.append(Check(
            "relations_jsonl_parsable",
            bool(relation_rows) and
            all(isinstance(row, dict) and "record" in row
                for row in relation_rows),
            "关系 JSONL 记录 %d 条，均可按行解析" % len(relation_rows),
            ARTIFACT_RELATIONS_JSONL))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step031


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 031 annotation_protocol_v1：标注协议校验与手册成文")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要任何外部文件）")
    parser.add_argument("--selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部内置自测名称")
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print("%s  %s" % ("PASS" if case["passed"] else "FAIL",
                              case["name"]))
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print("FAIL %s: actual=%r expected=%r" % (
                case["name"], case["actual"], case["expected"]))
        print("自测 %d/%d 通过" % (len(cases) - len(failed), len(cases)))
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
