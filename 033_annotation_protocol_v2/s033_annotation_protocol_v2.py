# -*- coding: utf-8 -*-
"""步骤 033/100 · annotation_protocol_v2（标注协议 v2 修订）。

规格（来自 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 修订标注手册，消除歧义
    输入  : 032 分歧案例
    输出  : 标注手册 v2
    产物  : outputs/033_annotation_v2.md
    验收  : 每条分歧案例在 v2 中有对应规则；版本变更记录在案

本模块把「从 v1 手册到 v2 手册的修订」变成一件可复算、可追溯、可校验的软件工作。
它真实实现以下能力，全部基于标准库（不依赖 difflib 之外的第三方包，LCS 为手写的
动态规划内核）：

    1. v1 -> v2 的纯标准库 LCS 逐行 diff：动态规划求最长公共子序列，回溯出
       编辑脚本，再归并为 equal / insert / delete / modify 四类块；可由块序列
       无损重建 v1 与 v2 的逐行内容（自测含已知参考结果）。
    2. 分歧案例 schema：案例 ID / 文本 / 两名标注者标签 / 争议点 / 裁决 /
       命中的规则列表，字段完整性、标签必须相异、ID 格式都做校验。
    3. 分歧 -> 新增或修订规则的双向绑定与覆盖率：分歧侧 resolved_by 与规则侧
       addresses 必须互相声明；每条分歧至少命中一条 added 或 revised 规则，
       未覆盖的条目被显式列出，并在验收里判为不合格。
    4. 变更记录 changelog：类型 / 位置 / 前文本 / 后文本 / 理由 / 关联分歧 ID /
       时间 / 序号，由规则清单真实派生，写成 JSONL。
    5. 语义化版本号（SemVer 解析、比较、bump）与内容 SHA-256 指纹：对 v1/v2
       手册逐行内容、结构化协议对象分别计算指纹，并写入产物供复核。
    6. 规则冲突与重复检测：同位置给出不同后文本视为冲突；规范化文本相同或
       三元组 (位置, 变更类型, 后文本) 相同视为重复。
    7. v1 规则保留/删除的守恒校验：每条 v1 规则在 v2 中必须恰好以 kept /
       revised / deleted 之一被引用，added 规则不得携带 v1_ref。
    8. 协议四要素完整性（承 031）：每个标签须有 定义 + 正例 + 反例 + 边界规则。
    9. 多格式渲染：主产物 Markdown、结构化 JSON、规则 CSV、分歧 CSV、
       changelog JSONL、diff JSON、自测 JSON、核验 JSON。

它明确不做、也绝不伪装做的事：
    * 不代替研究者撰写规则内容、裁决结论或版本号；分歧案例、v2 规则、手册逐行
      文本都来自 ``selftest_inputs/033_input.json``（real 模式为 ``inputs/033_input.json``），
      缺输入即由框架抛 EvidenceError 阻塞，绝不填造数据。
    * 不把「格式通过」说成「标注质量已达标」；只做结构完整性、覆盖率、守恒、
      冲突与重复的可复算校验，并如实呈现未覆盖项。
    * 不把自检合成材料冒充真实研究证据；产物自带数据血缘标记。
    * 不假装能替人做裁决或审批；requires_human 为 False，因为本步是纯计算与留痕。

可直接单跑：

    python 033_annotation_protocol_v2/s033_annotation_protocol_v2.py --self-test
    python 033_annotation_protocol_v2/s033_annotation_protocol_v2.py --selftest
    python 033_annotation_protocol_v2/s033_annotation_protocol_v2.py --list-tests
    python -m research_agent run 033 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（033_annotation_protocol_v2/），不是 Python 包。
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 33
SLUG = "annotation_protocol_v2"

# 主产物名严格等于 spec_of(33).artifact_rel；其余为配套结构化产物。
ARTIFACT_MD = "033_annotation_v2.md"
ARTIFACT_JSON = "033_protocol_v2.json"
ARTIFACT_RULES_CSV = "033_rules.csv"
ARTIFACT_DISAGREEMENTS_CSV = "033_disagreements.csv"
ARTIFACT_CHANGELOG = "033_changelog.jsonl"
ARTIFACT_DIFF = "033_diff.json"
ARTIFACT_SELFTEST = "033_self_test.json"
ARTIFACT_VERIFY = "033_verification.json"

INPUT_NAME = "033_input"

# 方法学默认参数；运行时可被 ctx.config_value(key, default) 覆盖。
MIN_DEFINITION_CHARS = 12
MIN_POSITIVE_EXAMPLES = 1
MIN_NEGATIVE_EXAMPLES = 1
MIN_BOUNDARY_RULES = 1
MIN_RULE_TEXT_CHARS = 6

# 语义化版本：major.minor.patch[-prerelease][+build]
SEMVER_RE = re.compile(
    r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.\-]+))?(?:\+[0-9A-Za-z.\-]+)?$"
)
IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
LOCATION_RE = re.compile(r"^[A-Za-z0-9_.\-/]+$")
TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+\-]\d{2}:\d{2})$"
)

# 允许的枚举集合（有误即判输入不合规）。
CHANGE_TYPES = frozenset({"added", "revised", "kept", "deleted"})
DECISION_TYPES = frozenset({
    "revise_definition", "add_example", "add_boundary", "split_tag",
    "merge_tag", "remove_clause", "escalate", "keep",
})
COVERING_CHANGE_TYPES = frozenset({"added", "revised"})
CHANGE_TYPE_TO_LOG = {
    "added": "rule_added",
    "revised": "rule_revised",
    "kept": "rule_kept",
    "deleted": "rule_removed",
}
HUNK_OPS = ("equal", "insert", "delete", "modify")

CSV_RULE_FIELDS = (
    "rule_id", "change_type", "decision", "location", "before_text",
    "after_text", "text", "addresses", "v1_ref", "tag", "reason",
)
CSV_CASE_FIELDS = (
    "case_id", "text", "annotator_a_label", "annotator_b_label",
    "dispute_point", "adjudication", "resolved_by", "covered",
    "covering_rules",
)
CHANGELOG_FIELDS = (
    "sequence", "rule_id", "change_type", "location", "before_text",
    "after_text", "reason", "related_disagreement_ids", "timestamp",
)

REQUIRED_TOP_KEYS = (
    "title", "annotation_target", "v1_version", "v2_version",
    "base_timestamp", "v1_manual_lines", "v2_manual_lines",
    "v1_rules", "tags", "disagreements", "rules",
)


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分「输入不合规」与「程序/计算错误」）
# ---------------------------------------------------------------------------


class ProtocolInputError(ValueError):
    """顶层输入材料缺失关键字段或结构不合规（研究方尚未提供合格材料）。"""


class DisagreementSchemaError(ValueError):
    """分歧案例 schema 不合规：字段缺失、标签相同、ID 非法或重复。"""


class RuleSchemaError(ValueError):
    """v2 规则 schema 不合规：枚举越界、字段为空或 v1_ref 约束违背。"""


class VersionOrderError(ValueError):
    """语义化版本号解析失败或 v1->v2 版本顺序不合规。"""


class DiffComputationError(ValueError):
    """LCS 逐行 diff 计算或块重建失败（程序/计算错误，非输入问题）。"""


class FingerprintError(ValueError):
    """内容 SHA-256 指纹复算与产物记录不一致（程序/计算错误）。"""


# ---------------------------------------------------------------------------
# 2. dataclass 数据模型（每个都有 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Example:
    """标签的正例或反例文本，附带一句说明；与 031 的 Example 结构对齐。"""

    text: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "note": self.note}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Example":
        return cls(
            text=str(payload.get("text", "")),
            note=str(payload.get("note", "")),
        )

    def __str__(self) -> str:
        return self.text


@dataclass
class TagDefinition:
    """协议四要素载体：定义 + 正例 + 反例 + 边界规则（承 031）。"""

    name: str = ""
    definition: str = ""
    positive_examples: list[Example] = field(default_factory=list)
    negative_examples: list[Example] = field(default_factory=list)
    boundary_rules: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "definition": self.definition,
            "positive_examples": [e.to_dict() for e in self.positive_examples],
            "negative_examples": [e.to_dict() for e in self.negative_examples],
            "boundary_rules": list(self.boundary_rules),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TagDefinition":
        return cls(
            name=str(payload.get("name", "")),
            definition=str(payload.get("definition", "")),
            positive_examples=[
                Example.from_dict(e) for e in payload.get("positive_examples", [])
            ],
            negative_examples=[
                Example.from_dict(e) for e in payload.get("negative_examples", [])
            ],
            boundary_rules=[str(x) for x in payload.get("boundary_rules", [])],
        )


@dataclass
class V1Rule:
    """v1 手册中一条规则的登记项，用于保留/删除守恒校验的基线。"""

    rule_id: str = ""
    location: str = ""
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"rule_id": self.rule_id, "location": self.location, "text": self.text}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "V1Rule":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            location=str(payload.get("location", "")),
            text=str(payload.get("text", "")),
        )


@dataclass
class DisagreementCase:
    """分歧案例 schema：案例 ID / 文本 / 两名标注者标签 / 争议点 / 裁决 / 命中规则。"""

    case_id: str = ""
    text: str = ""
    annotator_a_label: str = ""
    annotator_b_label: str = ""
    dispute_point: str = ""
    adjudication: str = ""
    resolved_by: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "text": self.text,
            "annotator_a_label": self.annotator_a_label,
            "annotator_b_label": self.annotator_b_label,
            "dispute_point": self.dispute_point,
            "adjudication": self.adjudication,
            "resolved_by": list(self.resolved_by),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DisagreementCase":
        return cls(
            case_id=str(payload.get("case_id", "")),
            text=str(payload.get("text", "")),
            annotator_a_label=str(payload.get("annotator_a_label", "")),
            annotator_b_label=str(payload.get("annotator_b_label", "")),
            dispute_point=str(payload.get("dispute_point", "")),
            adjudication=str(payload.get("adjudication", "")),
            resolved_by=[str(x) for x in payload.get("resolved_by", [])],
        )

    @property
    def is_real_disagreement(self) -> bool:
        return normalize_text(self.annotator_a_label) != normalize_text(
            self.annotator_b_label
        )


@dataclass
class V2Rule:
    """v2 的一条新增/修订/保留/删除规则，含决策留痕与分歧关联。"""

    rule_id: str = ""
    change_type: str = ""
    decision: str = ""
    location: str = ""
    before_text: str = ""
    after_text: str = ""
    text: str = ""
    reason: str = ""
    addresses: list[str] = field(default_factory=list)
    v1_ref: str = ""
    tag: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "change_type": self.change_type,
            "decision": self.decision,
            "location": self.location,
            "before_text": self.before_text,
            "after_text": self.after_text,
            "text": self.text,
            "reason": self.reason,
            "addresses": list(self.addresses),
            "v1_ref": self.v1_ref,
            "tag": self.tag,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "V2Rule":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            change_type=str(payload.get("change_type", "")),
            decision=str(payload.get("decision", "")),
            location=str(payload.get("location", "")),
            before_text=str(payload.get("before_text", "")),
            after_text=str(payload.get("after_text", "")),
            text=str(payload.get("text", "")),
            reason=str(payload.get("reason", "")),
            addresses=[str(x) for x in payload.get("addresses", [])],
            v1_ref=str(payload.get("v1_ref", "")),
            tag=str(payload.get("tag", "")),
        )

    @property
    def covers_disagreements(self) -> bool:
        return self.change_type in COVERING_CHANGE_TYPES


@dataclass
class ChangeLogEntry:
    """变更记录条目：类型/位置/前后文本/理由/关联分歧 ID/时间/序号/规则 ID。"""

    sequence: int = 0
    rule_id: str = ""
    change_type: str = ""
    location: str = ""
    before_text: str = ""
    after_text: str = ""
    reason: str = ""
    related_disagreement_ids: list[str] = field(default_factory=list)
    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "rule_id": self.rule_id,
            "change_type": self.change_type,
            "location": self.location,
            "before_text": self.before_text,
            "after_text": self.after_text,
            "reason": self.reason,
            "related_disagreement_ids": list(self.related_disagreement_ids),
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeLogEntry":
        return cls(
            sequence=int(payload.get("sequence", 0)),
            rule_id=str(payload.get("rule_id", "")),
            change_type=str(payload.get("change_type", "")),
            location=str(payload.get("location", "")),
            before_text=str(payload.get("before_text", "")),
            after_text=str(payload.get("after_text", "")),
            reason=str(payload.get("reason", "")),
            related_disagreement_ids=[
                str(x) for x in payload.get("related_disagreement_ids", [])
            ],
            timestamp=str(payload.get("timestamp", "")),
        )

    def fields_complete(self) -> bool:
        """本条变更记录是否具备全部必填字段（前后文本允许为空字符串值）。"""
        return all(
            key in self.to_dict() and self.to_dict()[key] is not None
            for key in CHANGELOG_FIELDS
        ) and bool(normalize_text(self.location)) and bool(
            normalize_text(self.reason)
        ) and bool(normalize_text(self.timestamp)) and bool(
            normalize_text(self.change_type)
        )


@dataclass
class DiffHunk:
    """LCS 逐行 diff 的一个块：equal / insert / delete / modify。"""

    op: str = "equal"
    v1_start: int = 0
    v2_start: int = 0
    v1_lines: list[str] = field(default_factory=list)
    v2_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "op": self.op,
            "v1_start": self.v1_start,
            "v2_start": self.v2_start,
            "v1_lines": list(self.v1_lines),
            "v2_lines": list(self.v2_lines),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DiffHunk":
        return cls(
            op=str(payload.get("op", "equal")),
            v1_start=int(payload.get("v1_start", 0)),
            v2_start=int(payload.get("v2_start", 0)),
            v1_lines=[str(x) for x in payload.get("v1_lines", [])],
            v2_lines=[str(x) for x in payload.get("v2_lines", [])],
        )

    @property
    def is_change(self) -> bool:
        return self.op in ("insert", "delete", "modify")


@dataclass
class SemanticVersion:
    """语义化版本号：主/次/修订号与可选预发布标识。"""

    major: int = 0
    minor: int = 0
    patch: int = 0
    prerelease: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "major": self.major,
            "minor": self.minor,
            "patch": self.patch,
            "prerelease": self.prerelease,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SemanticVersion":
        return cls(
            major=int(payload.get("major", 0)),
            minor=int(payload.get("minor", 0)),
            patch=int(payload.get("patch", 0)),
            prerelease=str(payload.get("prerelease", "")),
        )

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        return base + (f"-{self.prerelease}" if self.prerelease else "")


@dataclass
class CoverageResult:
    """分歧 -> 规则双向绑定与覆盖率的计算结果。"""

    per_case: dict[str, list[str]] = field(default_factory=dict)
    uncovered: list[str] = field(default_factory=list)
    bidirectional_consistent: bool = True
    mismatches: list[str] = field(default_factory=list)
    coverage_ratio: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "per_case": {k: list(v) for k, v in self.per_case.items()},
            "uncovered": list(self.uncovered),
            "bidirectional_consistent": self.bidirectional_consistent,
            "mismatches": list(self.mismatches),
            "coverage_ratio": self.coverage_ratio,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageResult":
        per_case = {
            str(k): [str(x) for x in v]
            for k, v in payload.get("per_case", {}).items()
        }
        return cls(
            per_case=per_case,
            uncovered=[str(x) for x in payload.get("uncovered", [])],
            bidirectional_consistent=bool(
                payload.get("bidirectional_consistent", True)
            ),
            mismatches=[str(x) for x in payload.get("mismatches", [])],
            coverage_ratio=float(payload.get("coverage_ratio", 1.0)),
        )


@dataclass
class ProtocolV2:
    """本步的顶层领域对象：从输入材料装载的完整 v2 修订协议。"""

    title: str = ""
    annotation_target: str = ""
    v1_version: str = ""
    v2_version: str = ""
    base_timestamp: str = ""
    v1_manual_lines: list[str] = field(default_factory=list)
    v2_manual_lines: list[str] = field(default_factory=list)
    v1_rules: list[V1Rule] = field(default_factory=list)
    tags: list[TagDefinition] = field(default_factory=list)
    disagreements: list[DisagreementCase] = field(default_factory=list)
    rules: list[V2Rule] = field(default_factory=list)
    data_origin: str = "RESEARCHER_INPUT"

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "annotation_target": self.annotation_target,
            "v1_version": self.v1_version,
            "v2_version": self.v2_version,
            "base_timestamp": self.base_timestamp,
            "v1_manual_lines": list(self.v1_manual_lines),
            "v2_manual_lines": list(self.v2_manual_lines),
            "v1_rules": [r.to_dict() for r in self.v1_rules],
            "tags": [t.to_dict() for t in self.tags],
            "disagreements": [d.to_dict() for d in self.disagreements],
            "rules": [r.to_dict() for r in self.rules],
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProtocolV2":
        return cls(
            title=str(payload.get("title", "")),
            annotation_target=str(payload.get("annotation_target", "")),
            v1_version=str(payload.get("v1_version", "")),
            v2_version=str(payload.get("v2_version", "")),
            base_timestamp=str(payload.get("base_timestamp", "")),
            v1_manual_lines=[str(x) for x in payload.get("v1_manual_lines", [])],
            v2_manual_lines=[str(x) for x in payload.get("v2_manual_lines", [])],
            v1_rules=[V1Rule.from_dict(r) for r in payload.get("v1_rules", [])],
            tags=[TagDefinition.from_dict(t) for t in payload.get("tags", [])],
            disagreements=[
                DisagreementCase.from_dict(d)
                for d in payload.get("disagreements", [])
            ],
            rules=[V2Rule.from_dict(r) for r in payload.get("rules", [])],
            data_origin=str(payload.get("data_origin", "RESEARCHER_INPUT")),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实工具函数（文本规范化、编辑距离、LCS、SemVer、指纹）
# ---------------------------------------------------------------------------


def normalize_text(text: Any) -> str:
    """把任意输入规整为「去首尾空白、内部空白折叠为单空格」的字符串。"""
    return " ".join(str(text).strip().split())


def normalize_lines(lines: Sequence[Any]) -> list[str]:
    """逐行规整；保留行序，不改行内容之外的语义（diff 使用原始行，避免误判）。"""
    return [str(line) for line in lines]


def levenshtein(a: Sequence[Any], b: Sequence[Any]) -> int:
    """纯标准库编辑距离（Levenshtein），用于文本相似度与已知参考值自测。"""
    seq_a = list(a)
    seq_b = list(b)
    m, n = len(seq_a), len(seq_b)
    if m == 0:
        return n
    if n == 0:
        return m
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        for j in range(1, n + 1):
            cost = 0 if seq_a[i - 1] == seq_b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[n]


def lcs_matrix(a: Sequence[Any], b: Sequence[Any]) -> list[list[int]]:
    """LCS 动态规划表：dp[i][j] = 后缀 a[i:] 与 b[j:] 的最长公共子序列长度。

    手写标准库内核（不调用 difflib），自底向上填表，返回完整矩阵供回溯与自测。
    """
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        row = dp[i]
        next_row = dp[i + 1]
        for j in range(n - 1, -1, -1):
            if a[i] == b[j]:
                row[j] = next_row[j + 1] + 1
            else:
                down = next_row[j]
                right = row[j + 1]
                row[j] = down if down >= right else right
    return dp


def lcs_length(a: Sequence[Any], b: Sequence[Any]) -> int:
    """返回两序列的最长公共子序列长度（lcs_matrix 的便捷入口）。"""
    return lcs_matrix(a, b)[0][0]


def lcs_edit_script(
    a: Sequence[Any],
    b: Sequence[Any],
    dp: Sequence[Sequence[int]] | None = None,
) -> list[tuple[str, Any]]:
    """沿 LCS 表回溯出确定性的编辑脚本。

    返回 (op, value) 序列，op 取 equal / delete / insert。
    当 a[i] != b[j] 且下方与右方 LCS 长度相等时优先 delete，保证结果确定性。
    """
    if dp is None:
        dp = lcs_matrix(a, b)
    i = j = 0
    m, n = len(a), len(b)
    ops: list[tuple[str, Any]] = []
    while i < m and j < n:
        if a[i] == b[j]:
            ops.append(("equal", a[i]))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            ops.append(("delete", a[i]))
            i += 1
        else:
            ops.append(("insert", b[j]))
            j += 1
    while i < m:
        ops.append(("delete", a[i]))
        i += 1
    while j < n:
        ops.append(("insert", b[j]))
        j += 1
    return ops


def line_diff(v1_lines: Sequence[Any], v2_lines: Sequence[Any]) -> list[tuple[str, str]]:
    """v1 -> v2 的纯标准库 LCS 逐行 diff 编辑脚本。"""
    a = normalize_lines(v1_lines)
    b = normalize_lines(v2_lines)
    return lcs_edit_script(a, b, lcs_matrix(a, b))


def group_hunks(ops: Sequence[tuple[str, Any]]) -> list[DiffHunk]:
    """把编辑脚本归并为 equal / insert / delete / modify 四类块。

    一段连续的非 equal 编辑里若既有 delete 又有 insert，则整体判为 modify
    块（修订）；仅 delete 为删除块，仅 insert 为新增块。块携带 v1/v2 起始行号，
    便于定位「位置」并记录到 changelog 与 diff 产物。
    """
    hunks: list[DiffHunk] = []
    i = 0
    p1 = p2 = 0
    total = len(ops)
    while i < total:
        op = ops[i][0]
        if op == "equal":
            start1, start2 = p1, p2
            values: list[str] = []
            while i < total and ops[i][0] == "equal":
                values.append(str(ops[i][1]))
                p1 += 1
                p2 += 1
                i += 1
            hunks.append(DiffHunk("equal", start1, start2, list(values), list(values)))
        else:
            start1, start2 = p1, p2
            removed: list[str] = []
            inserted: list[str] = []
            while i < total and ops[i][0] in ("delete", "insert"):
                if ops[i][0] == "delete":
                    removed.append(str(ops[i][1]))
                    p1 += 1
                else:
                    inserted.append(str(ops[i][1]))
                    p2 += 1
                i += 1
            if removed and inserted:
                hunks.append(DiffHunk("modify", start1, start2, removed, inserted))
            elif removed:
                hunks.append(DiffHunk("delete", start1, start2, removed, []))
            else:
                hunks.append(DiffHunk("insert", start1, start2, [], inserted))
    return hunks


def rebuild_from_hunks(hunks: Sequence[DiffHunk]) -> tuple[list[str], list[str]]:
    """由块序列无损重建 v1、v2 逐行内容；用于校验 diff 的可逆性。"""
    v1: list[str] = []
    v2: list[str] = []
    for hunk in hunks:
        v1.extend(hunk.v1_lines)
        v2.extend(hunk.v2_lines)
    return v1, v2


def classify_change_blocks(hunks: Sequence[DiffHunk]) -> dict[str, int]:
    """统计四类块的个数，供验收断言「新增/删除/修改块均存在」使用。"""
    counts = {op: 0 for op in HUNK_OPS}
    for hunk in hunks:
        if hunk.op in counts:
            counts[hunk.op] += 1
        else:
            raise DiffComputationError(f"未知 diff 块类型：{hunk.op!r}")
    return counts


def validate_diff_rebuilds(
    hunks: Sequence[DiffHunk],
    v1_lines: Sequence[str],
    v2_lines: Sequence[str],
) -> tuple[bool, str]:
    """校验块序列可逆重建 v1/v2；不一致时返回原因（不抛异常，便于如实报告）。"""
    rebuilt_v1, rebuilt_v2 = rebuild_from_hunks(hunks)
    if rebuilt_v1 != list(v1_lines):
        return False, "diff 块未能重建 v1 逐行内容"
    if rebuilt_v2 != list(v2_lines):
        return False, "diff 块未能重建 v2 逐行内容"
    return True, "块序列可逆重建 v1 与 v2"


def parse_semver(text: str) -> SemanticVersion:
    """解析语义化版本字符串；非法格式抛 VersionOrderError。"""
    match = SEMVER_RE.match(str(text).strip())
    if match is None:
        raise VersionOrderError(f"非法语义化版本号：{text!r}")
    return SemanticVersion(
        major=int(match.group(1)),
        minor=int(match.group(2)),
        patch=int(match.group(3)),
        prerelease=match.group(4) or "",
    )


def compare_semver(a: SemanticVersion, b: SemanticVersion) -> int:
    """比较两个语义化版本：a<b 返回 -1，相等返回 0，a>b 返回 1。"""
    for x, y in ((a.major, b.major), (a.minor, b.minor), (a.patch, b.patch)):
        if x < y:
            return -1
        if x > y:
            return 1
    if a.prerelease == b.prerelease:
        return 0
    if a.prerelease == "":
        return 1
    if b.prerelease == "":
        return -1
    return -1 if a.prerelease < b.prerelease else 1


def bump_semver(version: SemanticVersion, part: str = "minor") -> SemanticVersion:
    """按 major/minor/patch 递增版本号并归零低位。"""
    if part == "major":
        return SemanticVersion(version.major + 1, 0, 0)
    if part == "minor":
        return SemanticVersion(version.major, version.minor + 1, 0)
    if part == "patch":
        return SemanticVersion(version.major, version.minor, version.patch + 1)
    raise VersionOrderError(f"未知版本递增位：{part!r}")


def semver_to_text(version: SemanticVersion) -> str:
    """把 SemanticVersion 还原为标准字符串（与 __str__ 一致，便于往返自测）。"""
    return str(version)


def content_fingerprint(lines: Sequence[Any]) -> str:
    """对逐行内容计算 SHA-256 指纹：以换行拼接后取 UTF-8 字节的哈希。"""
    payload = "\n".join(str(line) for line in lines).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def object_fingerprint(obj: Any) -> str:
    """对结构化对象计算确定性 SHA-256 指纹（复用 io 的固定排序键序列化）。"""
    return io.sha256_obj(obj)


def is_iso_timestamp(text: str) -> bool:
    """时间戳格式校验（ISO 8601，带 Z 或时区偏移）。"""
    return bool(TIMESTAMP_RE.match(str(text).strip()))


# ---------------------------------------------------------------------------
# 4. 核心算法：schema 校验、双向绑定覆盖率、冲突重复、守恒、四要素、changelog
# ---------------------------------------------------------------------------


def validate_disagreements(cases: Sequence[DisagreementCase]) -> list[str]:
    """分歧案例 schema 校验：字段完整、标签相异、ID 合法且不重复。"""
    errors: list[str] = []
    seen: set[str] = set()
    for case in cases:
        cid = case.case_id
        if not IDENTIFIER_RE.match(cid):
            errors.append(f"分歧案例 ID 非法：{cid!r}")
        if cid in seen:
            errors.append(f"分歧案例 ID 重复：{cid}")
        seen.add(cid)
        for field_name in (
            "text", "annotator_a_label", "annotator_b_label",
            "dispute_point", "adjudication",
        ):
            value = normalize_text(getattr(case, field_name))
            if not value:
                errors.append(f"{cid}:字段 {field_name} 为空")
        if not case.is_real_disagreement:
            errors.append(f"{cid}:两名标注者标签相同，不构成分歧")
        for rid in case.resolved_by:
            if not IDENTIFIER_RE.match(str(rid)):
                errors.append(f"{cid}:命中规则 ID 非法 {rid!r}")
    return errors


def validate_rules(rules: Sequence[V2Rule]) -> list[str]:
    """v2 规则 schema 校验：枚举合法、字段完整、v1_ref 约束、ID 唯一。"""
    errors: list[str] = []
    seen: set[str] = set()
    for rule in rules:
        rid = rule.rule_id
        if not IDENTIFIER_RE.match(rid):
            errors.append(f"规则 ID 非法：{rid!r}")
        if rid in seen:
            errors.append(f"规则 ID 重复：{rid}")
        seen.add(rid)
        if rule.change_type not in CHANGE_TYPES:
            errors.append(f"{rid}:变更类型非法 {rule.change_type!r}")
        if rule.decision not in DECISION_TYPES:
            errors.append(f"{rid}:决策类型非法 {rule.decision!r}")
        if not LOCATION_RE.match(rule.location):
            errors.append(f"{rid}:位置格式非法 {rule.location!r}")
        if len(normalize_text(rule.text)) < MIN_RULE_TEXT_CHARS:
            errors.append(f"{rid}:规则正文过短")
        if not normalize_text(rule.reason):
            errors.append(f"{rid}:修订理由为空")
        if rule.change_type == "added" and rule.v1_ref:
            errors.append(f"{rid}:added 规则不应携带 v1_ref")
        if rule.change_type != "added" and not rule.v1_ref:
            errors.append(f"{rid}:{rule.change_type} 规则缺 v1_ref")
        for cid in rule.addresses:
            if not IDENTIFIER_RE.match(str(cid)):
                errors.append(f"{rid}:关联分歧 ID 非法 {cid!r}")
    return errors


def validate_version(v1_text: str, v2_text: str) -> list[str]:
    """版本号校验：v2 必须是合法且高于 v1 的语义化版本，且主版本号提升。"""
    errors: list[str] = []
    try:
        sv1 = parse_semver(v1_text)
        sv2 = parse_semver(v2_text)
    except VersionOrderError as exc:
        return [str(exc)]
    if compare_semver(sv2, sv1) <= 0:
        errors.append(f"v2 版本 {v2_text} 未高于 v1 版本 {v1_text}")
    if sv2.major <= sv1.major:
        errors.append("主版本号未提升，不符合 v1 -> v2 的大版本修订")
    return errors


def coverage_map(
    cases: Sequence[DisagreementCase],
    rules: Sequence[V2Rule],
) -> CoverageResult:
    """计算分歧 -> 规则的双向绑定与覆盖率。

    覆盖判定：分歧的 resolved_by 中至少有一个指向 change_type 为 added 或
    revised 的规则。双向一致性：分歧侧 resolved_by 与规则侧 addresses 必须
    互相声明；任一方向缺失都记录到 mismatches。未覆盖的分歧显式列入 uncovered。
    """
    rule_by_id: dict[str, V2Rule] = {r.rule_id: r for r in rules}
    case_by_id: dict[str, DisagreementCase] = {c.case_id: c for c in cases}
    per_case: dict[str, list[str]] = {}
    uncovered: list[str] = []
    mismatches: list[str] = []

    for case in cases:
        hits = [
            rid for rid in case.resolved_by
            if rid in rule_by_id
            and rule_by_id[rid].change_type in COVERING_CHANGE_TYPES
        ]
        per_case[case.case_id] = hits
        if not hits:
            uncovered.append(case.case_id)
        for rid in case.resolved_by:
            rule = rule_by_id.get(rid)
            if rule is None:
                mismatches.append(f"{case.case_id}->未定义规则:{rid}")
            elif case.case_id not in rule.addresses:
                mismatches.append(f"{case.case_id}->规则未反向声明:{rid}")

    for rule in rules:
        for cid in rule.addresses:
            case = case_by_id.get(cid)
            if case is None:
                mismatches.append(f"{rule.rule_id}->未定义分歧:{cid}")
            elif rule.rule_id not in case.resolved_by:
                mismatches.append(f"{rule.rule_id}->分歧未反向声明:{cid}")

    total = len(cases)
    ratio = (total - len(uncovered)) / total if total else 1.0
    return CoverageResult(
        per_case=per_case,
        uncovered=uncovered,
        bidirectional_consistent=not mismatches,
        mismatches=mismatches,
        coverage_ratio=ratio,
    )


def detect_duplicate_rules(rules: Sequence[V2Rule]) -> list[tuple[str, str, str]]:
    """重复检测：规范化正文相同，或 (位置, 变更类型, 后文本) 三元组相同。

    返回 (已见规则ID, 当前规则ID, 原因) 三元组列表；空列表表示无重复。
    """
    seen_text: dict[str, str] = {}
    seen_triplet: dict[tuple[str, str, str], str] = {}
    pairs: list[tuple[str, str, str]] = []
    for rule in rules:
        text_key = normalize_text(rule.text)
        triplet = (
            rule.location,
            rule.change_type,
            normalize_text(rule.after_text),
        )
        if text_key in seen_text:
            pairs.append((seen_text[text_key], rule.rule_id, "duplicate_text"))
        else:
            seen_text[text_key] = rule.rule_id
        if triplet in seen_triplet:
            pairs.append(
                (seen_triplet[triplet], rule.rule_id, "duplicate_location_change")
            )
        else:
            seen_triplet[triplet] = rule.rule_id
    return pairs


def detect_conflicting_rules(rules: Sequence[V2Rule]) -> list[tuple[str, str, str]]:
    """冲突检测：同一位置存在两条 added/revised 规则但给出不同后文本。

    这类规则对同一位置给出互相矛盾的裁决，属于必须显式暴露的协议冲突。
    """
    by_location: dict[str, list[V2Rule]] = {}
    pairs: list[tuple[str, str, str]] = []
    for rule in rules:
        if rule.change_type in ("added", "revised"):
            by_location.setdefault(rule.location, []).append(rule)
    for location, group in by_location.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                left = group[i]
                right = group[j]
                if normalize_text(left.after_text) != normalize_text(
                    right.after_text
                ):
                    pairs.append(
                        (left.rule_id, right.rule_id, "location_conflict:" + location)
                    )
    return pairs


def check_conservation(
    v1_rules: Sequence[V1Rule],
    v2_rules: Sequence[V2Rule],
) -> tuple[bool, list[str]]:
    """v1 规则保留/删除守恒校验。

    每条 v1 规则在 v2 中必须恰好被一条 kept/revised/deleted 规则引用；
    added 规则不得携带 v1_ref；任何 v1_ref 都必须指向真实的 v1 规则。
    """
    v1_ids = [r.rule_id for r in v1_rules]
    v1_id_set = set(v1_ids)
    issues: list[str] = []
    refs: dict[str, list[str]] = {}
    for rule in v2_rules:
        if rule.change_type == "added":
            if rule.v1_ref:
                issues.append(f"{rule.rule_id}:added 规则携带了 v1_ref")
            continue
        if not rule.v1_ref:
            issues.append(f"{rule.rule_id}:{rule.change_type} 规则缺 v1_ref")
            continue
        refs.setdefault(rule.v1_ref, []).append(rule.rule_id)
    for vid in v1_ids:
        hits = refs.get(vid, [])
        if not hits:
            issues.append(f"v1 规则 {vid} 在 v2 中无对应保留/修订/删除")
        elif len(hits) > 1:
            issues.append(f"v1 规则 {vid} 被多条 v2 规则引用：{hits}")
    for vid in refs:
        if vid not in v1_id_set:
            issues.append(f"v1_ref {vid} 不存在于 v1 规则清单")
    return (not issues), issues


def validate_four_elements(
    tags: Sequence[TagDefinition],
    min_definition: int,
    min_positive: int,
    min_negative: int,
    min_boundary: int,
) -> list[str]:
    """协议四要素完整性校验（承 031）：定义 + 正例 + 反例 + 边界规则。"""
    issues: list[str] = []
    for tag in tags:
        name = normalize_text(tag.name) or "<unnamed>"
        if len(normalize_text(tag.definition)) < min_definition:
            issues.append(f"{name}:定义不足 {min_definition} 字符")
        if len(tag.positive_examples) < min_positive:
            issues.append(f"{name}:正例不足 {min_positive} 条")
        if len(tag.negative_examples) < min_negative:
            issues.append(f"{name}:反例不足 {min_negative} 条")
        if len(tag.boundary_rules) < min_boundary:
            issues.append(f"{name}:边界规则不足 {min_boundary} 条")
        for idx, example in enumerate(tag.positive_examples):
            if not normalize_text(example.text):
                issues.append(f"{name}:正例[{idx}]文本为空")
        for idx, example in enumerate(tag.negative_examples):
            if not normalize_text(example.text):
                issues.append(f"{name}:反例[{idx}]文本为空")
    return issues


def build_changelog(
    rules: Sequence[V2Rule],
    base_timestamp: str,
) -> list[ChangeLogEntry]:
    """由 v2 规则清单真实派生变更记录。

    每条规则生成一条 changelog 条目（含 kept），字段覆盖：类型 / 位置 /
    前文本 / 后文本 / 理由 / 关联分歧 ID / 时间 / 序号 / 规则 ID。
    """
    entries: list[ChangeLogEntry] = []
    for index, rule in enumerate(rules, 1):
        entries.append(
            ChangeLogEntry(
                sequence=index,
                rule_id=rule.rule_id,
                change_type=CHANGE_TYPE_TO_LOG.get(rule.change_type, "rule_kept"),
                location=rule.location,
                before_text=rule.before_text,
                after_text=rule.after_text,
                reason=rule.reason,
                related_disagreement_ids=list(rule.addresses),
                timestamp=base_timestamp,
            )
        )
    return entries


def changelog_related_ids_valid(
    entries: Sequence[ChangeLogEntry],
    cases: Sequence[DisagreementCase],
) -> bool:
    """变更记录里关联的分歧 ID 必须都真实存在于分歧清单。"""
    valid = {c.case_id for c in cases}
    for entry in entries:
        for cid in entry.related_disagreement_ids:
            if cid not in valid:
                return False
    return True


# ---------------------------------------------------------------------------
# 5. 输入装载（数据血缘来自 require_input / 可选上游）
# ---------------------------------------------------------------------------


def load_protocol(ctx: Any) -> ProtocolV2:
    """装载本步输入材料并做顶层结构校验。

    real 模式读 inputs/033_input.json，selftest 模式读 selftest_inputs/033_input.json；
    任一缺失都由框架的 require_input 抛 EvidenceError 阻塞，不返回兜底数据。
    """
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise ProtocolInputError(f"{INPUT_NAME} 顶层必须是 JSON 对象")
    missing = [k for k in REQUIRED_TOP_KEYS if k not in raw]
    if missing:
        raise ProtocolInputError(f"{INPUT_NAME} 缺关键字段：{missing}")
    if ctx.is_selftest:
        if raw.get("synthetic") is not True:
            raise ProtocolInputError("自检材料必须标注 synthetic=true")
        if "SYNTHETIC" not in str(raw.get("notice", "")):
            raise ProtocolInputError("自检材料必须带 SYNTHETIC 声明")
    protocol = ProtocolV2.from_dict(raw)
    protocol.data_origin = (
        "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    )
    if not protocol.v1_manual_lines or not protocol.v2_manual_lines:
        raise ProtocolInputError("v1/v2 手册逐行内容不得为空")
    if not protocol.disagreements:
        raise ProtocolInputError("分歧案例清单不得为空")
    if not protocol.rules:
        raise ProtocolInputError("v2 规则清单不得为空")
    return protocol


def probe_upstream(ctx: Any, num: int) -> dict[str, Any]:
    """可选读取上游步骤产物；存在则纳入数据血缘，缺失不作失败。

    返回可用性描述写入 metrics，如实记录来源可用/不可用，不伪造上游产物。
    """
    try:
        view = ctx.upstream(num, optional=True)
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": "probe_error", "detail": repr(exc)}
    if view is None:
        return {"available": False, "reason": "artifact_absent"}
    try:
        files = view.files()
        return {"available": True, "files": len(files)}
    except Exception as exc:  # noqa: BLE001
        return {"available": True, "files": 0, "detail": repr(exc)}


# ---------------------------------------------------------------------------
# 6. 产物渲染（Markdown + JSON/CSV + changelog JSONL + diff + 核验记录）
# ---------------------------------------------------------------------------


def render_markdown(
    protocol: ProtocolV2,
    hunks: Sequence[DiffHunk],
    coverage: CoverageResult,
    changelog: Sequence[ChangeLogEntry],
    counts: dict[str, int],
    fp_v1: str,
    fp_v2: str,
    version_errors: Sequence[str],
    four_issues: Sequence[str],
    duplicates: Sequence[tuple[str, str, str]],
    conflicts: Sequence[tuple[str, str, str]],
    conservation_issues: Sequence[str],
) -> str:
    """渲染主产物 033_annotation_v2.md：手册正文 + 修订留痕 + 逐行 diff + 校验结论。"""
    lines: list[str] = []
    lines.append(f"# 标注手册 {protocol.v2_version}：{protocol.title}")
    lines.append("")
    lines.append(
        f"> 数据来源：{protocol.data_origin}；自检合成材料不代表研究结论。"
    )
    lines.append(
        f"> 标注对象：{protocol.annotation_target}；由 v1 "
        f"{protocol.v1_version} 修订而来。"
    )
    lines.append("")

    lines.append("## 1. 版本与内容指纹")
    lines.append("")
    lines.append(
        io.markdown_table(
            ["项目", "值"],
            [
                ["v1 版本", protocol.v1_version],
                ["v2 版本", protocol.v2_version],
                ["v1 逐行内容 SHA-256", fp_v1],
                ["v2 逐行内容 SHA-256", fp_v2],
                ["版本校验", "通过" if not version_errors else "; ".join(version_errors)],
            ],
        )
    )

    lines.append("## 2. 标签定义（协议四要素，承 031）")
    lines.append("")
    for tag in protocol.tags:
        lines.append(f"### 标签：{tag.name}")
        lines.append("")
        lines.append(f"- 定义：{tag.definition}")
        lines.append(
            "- 正例：" + ("; ".join(e.text for e in tag.positive_examples) or "无")
        )
        lines.append(
            "- 反例：" + ("; ".join(e.text for e in tag.negative_examples) or "无")
        )
        lines.append(
            "- 边界规则：" + ("; ".join(tag.boundary_rules) or "无")
        )
        lines.append("")
    lines.append(
        io.markdown_table(
            ["标签", "定义长度", "正例数", "反例数", "边界规则数"],
            [
                [
                    t.name,
                    len(normalize_text(t.definition)),
                    len(t.positive_examples),
                    len(t.negative_examples),
                    len(t.boundary_rules),
                ]
                for t in protocol.tags
            ],
        )
    )

    lines.append("## 3. 分歧案例与对应规则（逐条）")
    lines.append("")
    case_rows = []
    for case in protocol.disagreements:
        hits = coverage.per_case.get(case.case_id, [])
        status = "已覆盖" if hits else "未覆盖"
        case_rows.append(
            [
                case.case_id,
                case.text,
                case.annotator_a_label,
                case.annotator_b_label,
                case.dispute_point,
                case.adjudication,
                ", ".join(case.resolved_by) or "无",
                status,
            ]
        )
        lines.append(
            f"- **{case.case_id}**：{case.text}（A={case.annotator_a_label}，"
            f"B={case.annotator_b_label}）"
        )
        lines.append(f"  - 争议点：{case.dispute_point}")
        lines.append(f"  - 裁决：{case.adjudication}")
        lines.append(
            f"  - 命中 v2 规则：{', '.join(hits) if hits else '未覆盖（判不合格）'}"
        )
        lines.append("")
    lines.append(
        io.markdown_table(
            [
                "案例ID", "文本", "标注者A", "标注者B", "争议点",
                "裁决", "命中规则", "覆盖状态",
            ],
            case_rows,
        )
    )

    lines.append("## 4. v2 修订规则清单（decision_log 留痕）")
    lines.append("")
    lines.append(
        io.markdown_table(
            ["规则ID", "变更类型", "决策", "位置", "前文本", "后文本", "关联分歧", "v1来源"],
            [
                [
                    r.rule_id,
                    r.change_type,
                    r.decision,
                    r.location,
                    r.before_text,
                    r.after_text,
                    ", ".join(r.addresses) or "无",
                    r.v1_ref or "无",
                ]
                for r in protocol.rules
            ],
        )
    )
    for rule in protocol.rules:
        lines.append(f"- **{rule.rule_id}** [{rule.change_type}/{rule.decision}]：{rule.text}")
        lines.append(f"  - 理由：{rule.reason}")
        lines.append("")

    lines.append("## 5. 版本变更记录 changelog")
    lines.append("")
    lines.append(
        io.markdown_table(
            ["序号", "规则ID", "类型", "位置", "前文本", "后文本", "关联分歧", "时间"],
            [
                [
                    e.sequence,
                    e.rule_id,
                    e.change_type,
                    e.location,
                    e.before_text,
                    e.after_text,
                    ", ".join(e.related_disagreement_ids) or "无",
                    e.timestamp,
                ]
                for e in changelog
            ],
        )
    )

    lines.append("## 6. v1 -> v2 LCS 逐行 diff（新增/删除/修改块）")
    lines.append("")
    lines.append(
        io.markdown_table(
            ["块类型", "v1起始行", "v2起始行", "v1内容", "v2内容"],
            [
                [
                    h.op,
                    h.v1_start,
                    h.v2_start,
                    " / ".join(h.v1_lines) or "（空）",
                    " / ".join(h.v2_lines) or "（空）",
                ]
                for h in hunks
            ],
        )
    )
    lines.append(
        "块统计：equal={equal}、insert={insert}、delete={delete}、modify={modify}。".format(
            **counts
        )
    )
    lines.append("")

    lines.append("## 7. 覆盖率与校验结论（如实呈现）")
    lines.append("")
    conclusions = [
        ["分歧案例总数", len(protocol.disagreements)],
        ["已覆盖分歧数", len(protocol.disagreements) - len(coverage.uncovered)],
        ["覆盖率", round(coverage.coverage_ratio, 6)],
        ["未覆盖分歧", ", ".join(coverage.uncovered) or "无"],
        ["双向绑定一致", "是" if coverage.bidirectional_consistent else "否"],
        ["双向绑定异常", "; ".join(coverage.mismatches) or "无"],
        ["规则重复", len(duplicates)],
        ["规则冲突", len(conflicts)],
        ["v1规则守恒问题", "; ".join(conservation_issues) or "无"],
        ["四要素问题", "; ".join(four_issues) or "无"],
        ["changelog 条数", len(changelog)],
    ]
    lines.append(io.markdown_table(["项目", "值"], conclusions))
    if coverage.uncovered:
        lines.append(
            "> 以下分歧未命中任何新增或修订规则，按验收标准判为不合格："
            + ", ".join(coverage.uncovered)
        )
    lines.append("")
    return "\n".join(lines)


def render_rules_csv(
    rules: Sequence[V2Rule],
    coverage: CoverageResult,
) -> list[dict[str, Any]]:
    """把 v2 规则渲染为 CSV 行（list[dict]，供 store.write_csv 使用）。"""
    rows: list[dict[str, Any]] = []
    for rule in rules:
        rows.append(
            {
                "rule_id": rule.rule_id,
                "change_type": rule.change_type,
                "decision": rule.decision,
                "location": rule.location,
                "before_text": rule.before_text,
                "after_text": rule.after_text,
                "text": rule.text,
                "addresses": json.dumps(rule.addresses, ensure_ascii=False),
                "v1_ref": rule.v1_ref,
                "tag": rule.tag,
                "reason": rule.reason,
            }
        )
    return rows


def render_disagreements_csv(
    cases: Sequence[DisagreementCase],
    coverage: CoverageResult,
) -> list[dict[str, Any]]:
    """把分歧案例与覆盖状态渲染为 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for case in cases:
        hits = coverage.per_case.get(case.case_id, [])
        rows.append(
            {
                "case_id": case.case_id,
                "text": case.text,
                "annotator_a_label": case.annotator_a_label,
                "annotator_b_label": case.annotator_b_label,
                "dispute_point": case.dispute_point,
                "adjudication": case.adjudication,
                "resolved_by": json.dumps(case.resolved_by, ensure_ascii=False),
                "covered": bool(hits),
                "covering_rules": ", ".join(hits),
            }
        )
    return rows


def render_changelog_records(
    entries: Sequence[ChangeLogEntry],
) -> list[dict[str, Any]]:
    """把变更记录渲染为 JSONL 记录（list[dict]，供 store.write_jsonl 使用）。"""
    return [entry.to_dict() for entry in entries]


def render_diff_records(hunks: Sequence[DiffHunk]) -> list[dict[str, Any]]:
    """把 LCS diff 块渲染为可序列化的记录列表。"""
    return [hunk.to_dict() for hunk in hunks]


def render_verification(
    protocol: ProtocolV2,
    coverage: CoverageResult,
    counts: dict[str, int],
    version_errors: Sequence[str],
    four_issues: Sequence[str],
    duplicates: Sequence[tuple[str, str, str]],
    conflicts: Sequence[tuple[str, str, str]],
    conservation_ok: bool,
    conservation_issues: Sequence[str],
    rebuild_ok: bool,
    rebuild_note: str,
    fp_v1: str,
    fp_v2: str,
    fp_object: str,
) -> dict[str, Any]:
    """组装核验记录（供 033_verification.json），记录全部可复算结论。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "v1_version": protocol.v1_version,
        "v2_version": protocol.v2_version,
        "disagreement_total": len(protocol.disagreements),
        "disagreement_covered": len(protocol.disagreements) - len(coverage.uncovered),
        "coverage_ratio": coverage.coverage_ratio,
        "uncovered_disagreements": list(coverage.uncovered),
        "bidirectional_consistent": coverage.bidirectional_consistent,
        "bidirectional_mismatches": list(coverage.mismatches),
        "change_block_counts": dict(counts),
        "version_errors": list(version_errors),
        "four_element_issues": list(four_issues),
        "duplicate_rule_pairs": [list(p) for p in duplicates],
        "conflict_rule_pairs": [list(p) for p in conflicts],
        "conservation_ok": conservation_ok,
        "conservation_issues": list(conservation_issues),
        "diff_rebuild_ok": rebuild_ok,
        "diff_rebuild_note": rebuild_note,
        "v1_content_sha256": fp_v1,
        "v2_content_sha256": fp_v2,
        "protocol_object_sha256": fp_object,
    }


# ---------------------------------------------------------------------------
# 7. 自测样本构造（模块级，供 self_test 使用；文本为中性英文，不含研究结论）
# ---------------------------------------------------------------------------


def _sample_tags() -> list[TagDefinition]:
    return [
        TagDefinition(
            name="claim",
            definition="a falsifiable or comparable substantive assertion",
            positive_examples=[
                Example("group A exceeds group B", "comparative"),
                Example("the treatment reduced the error", "causal"),
            ],
            negative_examples=[Example("we thank the sponsor", "acknowledgement")],
            boundary_rules=[
                "background sentences carry no label",
                "acknowledgements are excluded from claim",
            ],
        ),
        TagDefinition(
            name="method",
            definition="a concrete description of design and key parameters",
            positive_examples=[Example("randomized double blind design", "design")],
            negative_examples=[Example("the result beats prior work", "assertion")],
            boundary_rules=["sentences stating superiority belong to claim"],
        ),
    ]


def _sample_v1_rules() -> list[V1Rule]:
    return [
        V1Rule("V1-A", "tags/claim/definition", "a falsifiable assertion"),
        V1Rule("V1-B", "tags/method/definition", "a method description"),
        V1Rule("V1-C", "tags/claim/examples", "examples list"),
        V1Rule("V1-D", "tags/claim/boundary_rules", "background boundary"),
        V1Rule("V1-E", "rules/temp_clause", "ambiguous text defaults to claim"),
        V1Rule("V1-F", "ambiguity_flow/escalation", "third party adjudicates"),
    ]


def _sample_disagreements() -> list[DisagreementCase]:
    return [
        DisagreementCase(
            case_id="C-1", text="group A exceeds group B",
            annotator_a_label="claim", annotator_b_label="other",
            dispute_point="comparative sentence membership",
            adjudication="assign to claim and extend the definition",
            resolved_by=["N-1", "N-5"],
        ),
        DisagreementCase(
            case_id="C-2", text="we thank the sponsor",
            annotator_a_label="claim", annotator_b_label="other",
            dispute_point="acknowledgement mislabeled",
            adjudication="exclude from claim and add a boundary",
            resolved_by=["N-6"],
        ),
        DisagreementCase(
            case_id="C-3", text="randomized double blind design",
            annotator_a_label="method", annotator_b_label="claim",
            dispute_point="method versus assertion boundary",
            adjudication="assign to method and clarify boundary",
            resolved_by=["N-2"],
        ),
        DisagreementCase(
            case_id="C-4", text="ambiguous text defaults to claim",
            annotator_a_label="claim", annotator_b_label="method",
            dispute_point="temporary clause causes inconsistency",
            adjudication="remove clause and log the adjudication",
            resolved_by=["N-4", "N-8"],
        ),
    ]


def _sample_rules() -> list[V2Rule]:
    return [
        V2Rule(
            rule_id="N-1", change_type="revised", decision="revise_definition",
            location="tags/claim/definition",
            before_text="a falsifiable assertion",
            after_text="a falsifiable or comparable substantive assertion",
            text="extend claim definition to cover comparative sentences",
            reason="C-1 adjudication: comparative sentences belong to claim",
            addresses=["C-1"], v1_ref="V1-A", tag="claim",
        ),
        V2Rule(
            rule_id="N-2", change_type="revised", decision="revise_definition",
            location="tags/method/definition",
            before_text="a method description",
            after_text="a concrete description of design and key parameters",
            text="clarify method definition and its boundary with claim",
            reason="C-3 adjudication: sentences with parameters belong to method",
            addresses=["C-3"], v1_ref="V1-B", tag="method",
        ),
        V2Rule(
            rule_id="N-3", change_type="kept", decision="keep",
            location="tags/claim/examples",
            before_text="examples list", after_text="examples list",
            text="retain the existing positive and negative examples",
            reason="no disagreement arose for this part; conserve v1",
            addresses=[], v1_ref="V1-C", tag="claim",
        ),
        V2Rule(
            rule_id="N-4", change_type="revised", decision="revise_definition",
            location="ambiguity_flow/escalation",
            before_text="third party adjudicates",
            after_text="third party adjudicates and records each decision",
            text="adjudication must be recorded for traceability",
            reason="C-4 adjudication: decisions must be traceable",
            addresses=["C-4"], v1_ref="V1-F", tag="claim",
        ),
        V2Rule(
            rule_id="N-5", change_type="added", decision="add_boundary",
            location="rules/comparative_claim",
            before_text="", after_text="comparative sentences map to claim",
            text="new rule: comparative sentences are labeled claim",
            reason="C-1 adjudication: codify comparative sentence membership",
            addresses=["C-1"], v1_ref="", tag="claim",
        ),
        V2Rule(
            rule_id="N-6", change_type="added", decision="add_boundary",
            location="rules/acknowledgement",
            before_text="", after_text="acknowledgements are excluded from claim",
            text="new boundary: acknowledgements are never claim",
            reason="C-2 adjudication: exclude mislabeled acknowledgements",
            addresses=["C-2"], v1_ref="", tag="claim",
        ),
        V2Rule(
            rule_id="N-7", change_type="kept", decision="keep",
            location="tags/claim/boundary_rules",
            before_text="background boundary", after_text="background boundary",
            text="retain the background boundary rule from v1",
            reason="no disagreement arose for this part; conserve v1",
            addresses=[], v1_ref="V1-D", tag="claim",
        ),
        V2Rule(
            rule_id="N-8", change_type="deleted", decision="remove_clause",
            location="rules/temp_clause",
            before_text="ambiguous text defaults to claim", after_text="",
            text="remove the temporary clause that caused inconsistency",
            reason="C-4 adjudication: retire the disputed temporary clause",
            addresses=["C-4"], v1_ref="V1-E", tag="claim",
        ),
    ]


def _sample_protocol() -> ProtocolV2:
    return ProtocolV2(
        title="sample annotation protocol v2",
        annotation_target="sentence level labeling",
        v1_version="1.2.0",
        v2_version="2.0.0",
        base_timestamp="2026-11-15T09:00:00+00:00",
        v1_manual_lines=[
            "# manual v1", "tag claim: falsifiable assertion",
            "tag method: method description", "positive sample line",
            "negative sample line", "boundary: background excluded",
            "temporary clause text", "ambiguity: third party",
            "version 1.2.0",
        ],
        v2_manual_lines=[
            "# manual v2", "tag claim: comparable substantive assertion",
            "tag method: design and parameters", "positive sample line",
            "negative sample line", "new rule: comparative maps to claim",
            "new boundary: acknowledgement excluded",
            "boundary: background excluded", "ambiguity: third party",
            "version 2.0.0",
        ],
        v1_rules=_sample_v1_rules(),
        tags=_sample_tags(),
        disagreements=_sample_disagreements(),
        rules=_sample_rules(),
    )


def _mk_case(
    name: str,
    actual: Any,
    expected: Any,
    *,
    tolerance: float = 0.0,
) -> dict[str, Any]:
    """构造一个确定性自测用例；tolerance>0 时对数值做近似比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) and isinstance(
        expected, (int, float)
    ):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {
        "name": name,
        "passed": bool(passed),
        "actual": actual,
        "expected": expected,
    }


def _roundtrip_ok(obj: Any, klass: Any) -> bool:
    """通用 dataclass 往返一致性检查。"""
    return klass.from_dict(obj.to_dict()).to_dict() == obj.to_dict()


# ---------------------------------------------------------------------------
# 8. self_test（>=40 个确定性用例，含已知参考值；不依赖外部文件/网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_mk_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_mk_case("artifact_rel_matches", spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_mk_case("change_types_known", "revised" in CHANGE_TYPES, True))
    cases.append(_mk_case("decision_types_known", "add_boundary" in DECISION_TYPES, True))

    # --- 文本规范化 ---
    cases.append(_mk_case("normalize_spaces", normalize_text("  claim  type "), "claim type"))
    cases.append(_mk_case("normalize_empty", normalize_text("   "), ""))
    cases.append(_mk_case("normalize_none", normalize_text(None), "None"))
    cases.append(_mk_case("normalize_lines_len", len(normalize_lines(["a", "b", 3])), 3))

    # --- Levenshtein 已知参考值 ---
    cases.append(_mk_case("lev_kitten_sitting", levenshtein("kitten", "sitting"), 3))
    cases.append(_mk_case("lev_flaw_lawn", levenshtein("flaw", "lawn"), 2))
    cases.append(_mk_case("lev_empty_left", levenshtein("", "abc"), 3))
    cases.append(_mk_case("lev_empty_right", levenshtein("abc", ""), 3))
    cases.append(_mk_case("lev_identical", levenshtein("abc", "abc"), 0))

    # --- LCS 长度已知参考值 ---
    cases.append(_mk_case("lcs_classic", lcs_length("ABCBDAB", "BDCABA"), 4))
    cases.append(_mk_case("lcs_empty", lcs_length("", "abc"), 0))
    cases.append(_mk_case("lcs_identical", lcs_length("abcd", "abcd"), 4))
    cases.append(_mk_case("lcs_disjoint", lcs_length("ab", "cd"), 0))
    cases.append(
        _mk_case("lcs_matrix_shape", (len(lcs_matrix("ab", "xyz")), len(lcs_matrix("ab", "xyz")[0])), (3, 4))
    )

    # --- 逐行 diff 已知参考结果：["A","B","C"] -> ["A","X","C","D"] ---
    ref_ops = line_diff(["A", "B", "C"], ["A", "X", "C", "D"])
    cases.append(
        _mk_case(
            "diff_known_edit_script",
            [(op, val) for op, val in ref_ops],
            [
                ("equal", "A"), ("delete", "B"), ("insert", "X"),
                ("equal", "C"), ("insert", "D"),
            ],
        )
    )
    ref_hunks = group_hunks(ref_ops)
    cases.append(
        _mk_case("diff_known_hunk_ops", [h.op for h in ref_hunks],
                 ["equal", "modify", "equal", "insert"])
    )
    cases.append(
        _mk_case("diff_known_modify_content",
                 (ref_hunks[1].v1_lines, ref_hunks[1].v2_lines),
                 (["B"], ["X"]))
    )
    rebuilt_v1, rebuilt_v2 = rebuild_from_hunks(ref_hunks)
    cases.append(_mk_case("diff_known_rebuild_v1", rebuilt_v1, ["A", "B", "C"]))
    cases.append(_mk_case("diff_known_rebuild_v2", rebuilt_v2, ["A", "X", "C", "D"]))

    # --- diff 其它边界（已知参考） ---
    same_hunks = group_hunks(line_diff(["A", "B"], ["A", "B"]))
    cases.append(_mk_case("diff_identical_all_equal", [h.op for h in same_hunks], ["equal"]))
    cases.append(
        _mk_case("diff_identical_rebuild", rebuild_from_hunks(same_hunks),
                 (["A", "B"], ["A", "B"]))
    )
    ins_hunks = group_hunks(line_diff([], ["X", "Y"]))
    cases.append(_mk_case("diff_empty_to_two_insert", [h.op for h in ins_hunks], ["insert"]))
    cases.append(_mk_case("diff_insert_lines", ins_hunks[0].v2_lines, ["X", "Y"]))
    del_hunks = group_hunks(line_diff(["X", "Y"], []))
    cases.append(_mk_case("diff_two_to_empty_delete", [h.op for h in del_hunks], ["delete"]))
    cases.append(_mk_case("diff_delete_lines", del_hunks[0].v1_lines, ["X", "Y"]))
    mod_hunks = group_hunks(line_diff(["a", "b"], ["a", "c"]))
    cases.append(_mk_case("diff_modify_only", [h.op for h in mod_hunks], ["equal", "modify"]))
    cases.append(
        _mk_case("diff_classify_counts",
                 classify_change_blocks(ref_hunks),
                 {"equal": 2, "insert": 1, "delete": 0, "modify": 1})
    )
    ok_rebuild, note_rebuild = validate_diff_rebuilds(
        ref_hunks, ["A", "B", "C"], ["A", "X", "C", "D"]
    )
    cases.append(_mk_case("diff_rebuild_validates", ok_rebuild, True))
    bad_rebuild, _ = validate_diff_rebuilds(ref_hunks, ["A", "B", "C"], ["WRONG"])
    cases.append(_mk_case("diff_rebuild_detects_mismatch", bad_rebuild, False))

    # --- 真实样本 v1/v2 的 diff 三类块都要出现 ---
    sample = _sample_protocol()
    sample_hunks = group_hunks(line_diff(sample.v1_manual_lines, sample.v2_manual_lines))
    sample_counts = classify_change_blocks(sample_hunks)
    cases.append(_mk_case("sample_diff_has_insert", sample_counts["insert"] >= 1, True))
    cases.append(_mk_case("sample_diff_has_delete", sample_counts["delete"] >= 1, True))
    cases.append(_mk_case("sample_diff_has_modify", sample_counts["modify"] >= 1, True))
    cases.append(
        _mk_case("sample_diff_rebuild_v2",
                 rebuild_from_hunks(sample_hunks)[1], sample.v2_manual_lines)
    )
    cases.append(
        _mk_case("sample_diff_lcs_shared_lines",
                 sum(1 for h in sample_hunks if h.op == "equal" for _ in h.v1_lines), 4)
    )

    # --- SemVer 解析/比较/bump（已知参考值） ---
    cases.append(_mk_case("semver_parse_plain", parse_semver("2.0.0").to_dict(),
                          {"major": 2, "minor": 0, "patch": 0, "prerelease": ""}))
    cases.append(_mk_case("semver_parse_pre", parse_semver("1.2.3-beta.1+build.5").prerelease,
                          "beta.1"))
    cases.append(_mk_case("semver_parse_invalid", _raises(parse_semver, "1.2"), True))
    cases.append(_mk_case("semver_compare_lt", compare_semver(parse_semver("1.2.0"),
                          parse_semver("2.0.0")), -1))
    cases.append(_mk_case("semver_compare_gt", compare_semver(parse_semver("2.0.0"),
                          parse_semver("1.9.9")), 1))
    cases.append(_mk_case("semver_compare_eq", compare_semver(parse_semver("1.0.0"),
                          parse_semver("1.0.0")), 0))
    cases.append(_mk_case("semver_release_gt_pre", compare_semver(parse_semver("1.0.0"),
                          parse_semver("1.0.0-rc.1")), 1))
    cases.append(_mk_case("semver_bump_minor", str(bump_semver(parse_semver("1.2.0"))), "1.3.0"))
    cases.append(_mk_case("semver_bump_major", str(bump_semver(parse_semver("1.2.0"), "major")), "2.0.0"))
    cases.append(_mk_case("semver_bump_patch", str(bump_semver(parse_semver("1.2.0"), "patch")), "1.2.1"))
    cases.append(_mk_case("semver_roundtrip", _roundtrip_ok(parse_semver("3.4.5-rc.2"), SemanticVersion), True))
    cases.append(_mk_case("semver_to_text", semver_to_text(parse_semver("2.0.0")), "2.0.0"))

    # --- SHA-256 指纹已知参考值 ---
    cases.append(
        _mk_case("sha256_abc", content_fingerprint(["abc"]),
                 "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    )
    cases.append(
        _mk_case("sha256_empty", content_fingerprint([]),
                 "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    )
    cases.append(
        _mk_case("sha256_join", content_fingerprint(["a", "b"]),
                 hashlib.sha256(b"a\nb").hexdigest())
    )
    cases.append(
        _mk_case("object_fp_stable",
                 object_fingerprint({"a": 1}), object_fingerprint({"a": 1}))
    )
    cases.append(
        _mk_case("object_fp_changes",
                 object_fingerprint({"a": 1}) != object_fingerprint({"a": 2}), True)
    )

    # --- 时间戳 ---
    cases.append(_mk_case("timestamp_valid", is_iso_timestamp("2026-11-15T09:00:00+00:00"), True))
    cases.append(_mk_case("timestamp_invalid", is_iso_timestamp("2026/11/15"), False))

    # --- dataclass JSON 往返一致 ---
    cases.append(_mk_case("rt_example", _roundtrip_ok(Example("t", "n"), Example), True))
    cases.append(_mk_case("rt_tag", _roundtrip_ok(_sample_tags()[0], TagDefinition), True))
    cases.append(_mk_case("rt_v1rule", _roundtrip_ok(_sample_v1_rules()[0], V1Rule), True))
    cases.append(_mk_case("rt_case", _roundtrip_ok(_sample_disagreements()[0], DisagreementCase), True))
    cases.append(_mk_case("rt_rule", _roundtrip_ok(_sample_rules()[0], V2Rule), True))
    cases.append(_mk_case("rt_changelog", _roundtrip_ok(
        ChangeLogEntry(1, "N-1", "rule_revised", "loc", "a", "b", "why", ["C-1"], "ts"),
        ChangeLogEntry), True))
    cases.append(_mk_case("rt_diffhunk", _roundtrip_ok(
        DiffHunk("modify", 2, 3, ["x"], ["y"]), DiffHunk), True))
    cases.append(_mk_case("rt_coverage", _roundtrip_ok(
        CoverageResult({"C-1": ["N-1"]}, [], True, [], 1.0), CoverageResult), True))
    cases.append(_mk_case("rt_protocol", _roundtrip_ok(sample, ProtocolV2), True))

    # --- 分歧 schema 校验 ---
    cases.append(_mk_case("dis_schema_clean", validate_disagreements(_sample_disagreements()), []))
    same_label = DisagreementCase(
        case_id="C-9", text="x", annotator_a_label="claim",
        annotator_b_label="claim", dispute_point="d", adjudication="a",
        resolved_by=[],
    )
    cases.append(
        _mk_case("dis_schema_same_label",
                 any("相同" in e for e in validate_disagreements([same_label])), True)
    )
    empty_case = DisagreementCase(case_id="C-8", text="", annotator_a_label="a",
                                  annotator_b_label="b", dispute_point="", adjudication="")
    cases.append(
        _mk_case("dis_schema_empty_fields",
                 len(validate_disagreements([empty_case])) >= 2, True)
    )
    bad_id = DisagreementCase(case_id="bad id!", text="x", annotator_a_label="a",
                              annotator_b_label="b", dispute_point="d", adjudication="a")
    cases.append(
        _mk_case("dis_schema_bad_id",
                 any("ID 非法" in e for e in validate_disagreements([bad_id])), True)
    )

    # --- 规则 schema 校验 ---
    cases.append(_mk_case("rule_schema_clean", validate_rules(_sample_rules()), []))
    bad_decision = V2Rule.from_dict(_sample_rules()[0].to_dict())
    bad_decision.decision = "no_such_decision"
    cases.append(
        _mk_case("rule_schema_bad_decision",
                 any("决策类型非法" in e for e in validate_rules([bad_decision])), True)
    )
    added_with_ref = V2Rule.from_dict(_sample_rules()[4].to_dict())
    added_with_ref.v1_ref = "V1-A"
    cases.append(
        _mk_case("rule_schema_added_with_ref",
                 any("added 规则不应携带" in e for e in validate_rules([added_with_ref])), True)
    )

    # --- 版本校验 ---
    cases.append(_mk_case("version_clean", validate_version("1.2.0", "2.0.0"), []))
    cases.append(
        _mk_case("version_not_higher",
                 any("未高于" in e for e in validate_version("2.0.0", "1.9.9")), True)
    )
    cases.append(
        _mk_case("version_major_not_bumped",
                 any("主版本号" in e for e in validate_version("1.2.0", "1.3.0")), True)
    )
    cases.append(
        _mk_case("version_bad_string",
                 len(validate_version("v1", "v2")) >= 1, True)
    )

    # --- 双向绑定与覆盖率 ---
    cov = coverage_map(sample.disagreements, sample.rules)
    cases.append(_mk_case("coverage_no_uncovered", cov.uncovered, []))
    cases.append(_mk_case("coverage_ratio_full", cov.coverage_ratio, 1.0))
    cases.append(_mk_case("coverage_bidirectional", cov.bidirectional_consistent, True))
    cases.append(_mk_case("coverage_c1_hits", sorted(cov.per_case["C-1"]), ["N-1", "N-5"]))
    cases.append(_mk_case("coverage_c4_hits", cov.per_case["C-4"], ["N-4"]))
    broken_cases = [DisagreementCase.from_dict(c.to_dict()) for c in sample.disagreements]
    broken_cases[0].resolved_by = []
    cov_broken = coverage_map(broken_cases, sample.rules)
    cases.append(_mk_case("coverage_detects_uncovered", cov_broken.uncovered, ["C-1"]))
    cases.append(
        _mk_case("coverage_detects_mismatch",
                 cov_broken.bidirectional_consistent, False)
    )
    bad_link = [V2Rule.from_dict(r.to_dict()) for r in sample.rules]
    bad_link[0].addresses = []
    cov_mismatch = coverage_map(sample.disagreements, bad_link)
    cases.append(
        _mk_case("coverage_detects_reverse_mismatch",
                 any("反向" in m for m in cov_mismatch.mismatches), True)
    )

    # --- 冲突与重复检测（已知参考） ---
    cases.append(_mk_case("duplicates_none", detect_duplicate_rules(sample.rules), []))
    dup_rules = [
        V2Rule("D-1", "added", "add_boundary", "loc/x", "", "same", "same body", "why"),
        V2Rule("D-2", "added", "add_boundary", "loc/y", "", "same", "same body", "why"),
    ]
    cases.append(
        _mk_case("duplicates_found", len(detect_duplicate_rules(dup_rules)) >= 1, True)
    )
    cases.append(_mk_case("conflicts_none", detect_conflicting_rules(sample.rules), []))
    conflict_rules = [
        V2Rule("K-1", "revised", "revise_definition", "loc/shared", "a", "x", "body one", "why"),
        V2Rule("K-2", "added", "add_boundary", "loc/shared", "", "y", "body two", "why"),
    ]
    cases.append(
        _mk_case("conflicts_found", len(detect_conflicting_rules(conflict_rules)), 1)
    )
    no_conflict_rules = [
        V2Rule("K-3", "revised", "revise_definition", "loc/shared", "a", "x", "body one", "why"),
        V2Rule("K-4", "added", "add_boundary", "loc/shared", "", "x", "body two", "why"),
    ]
    cases.append(
        _mk_case("conflicts_same_after_text_none",
                 detect_conflicting_rules(no_conflict_rules), [])
    )

    # --- v1 规则守恒 ---
    cons_ok, cons_issues = check_conservation(sample.v1_rules, sample.rules)
    cases.append(_mk_case("conservation_ok", cons_ok, True))
    cases.append(_mk_case("conservation_no_issues", cons_issues, []))
    missing_ref = [V2Rule.from_dict(r.to_dict()) for r in sample.rules]
    missing_ref = [r for r in missing_ref if r.rule_id != "N-7"]
    cons_missing_ok, cons_missing_issues = check_conservation(sample.v1_rules, missing_ref)
    cases.append(_mk_case("conservation_detects_missing", cons_missing_ok, False))
    cases.append(
        _mk_case("conservation_missing_mentions_v1d",
                 any("V1-D" in i for i in cons_missing_issues), True)
    )
    double_ref = [V2Rule.from_dict(r.to_dict()) for r in sample.rules]
    double_ref.append(V2Rule.from_dict(double_ref[0].to_dict()))
    double_ref[-1].rule_id = "N-9"
    cons_double_ok, _ = check_conservation(sample.v1_rules, double_ref)
    cases.append(_mk_case("conservation_detects_double", cons_double_ok, False))

    # --- 四要素完整性 ---
    cases.append(
        _mk_case("four_elements_clean",
                 validate_four_elements(sample.tags, MIN_DEFINITION_CHARS,
                                        MIN_POSITIVE_EXAMPLES, MIN_NEGATIVE_EXAMPLES,
                                        MIN_BOUNDARY_RULES), [])
    )
    weak_tag = TagDefinition(name="weak", definition="short", positive_examples=[],
                             negative_examples=[], boundary_rules=[])
    cases.append(
        _mk_case("four_elements_detects_gaps",
                 len(validate_four_elements([weak_tag], MIN_DEFINITION_CHARS,
                                            MIN_POSITIVE_EXAMPLES, MIN_NEGATIVE_EXAMPLES,
                                            MIN_BOUNDARY_RULES)) >= 4, True)
    )
    cases.append(
        _mk_case("four_elements_config_override",
                 validate_four_elements(sample.tags, 999, 1, 1, 1),
                 [f"{t.name}:定义不足 999 字符" for t in sample.tags])
    )

    # --- changelog 派生 ---
    clog = build_changelog(sample.rules, sample.base_timestamp)
    cases.append(_mk_case("changelog_count", len(clog), len(sample.rules)))
    cases.append(_mk_case("changelog_fields_complete",
                          all(e.fields_complete() for e in clog), True))
    cases.append(_mk_case("changelog_first_type", clog[0].change_type, "rule_revised"))
    cases.append(_mk_case("changelog_added_type",
                          clog[4].change_type, "rule_added"))
    cases.append(_mk_case("changelog_related_valid",
                          changelog_related_ids_valid(clog, sample.disagreements), True))
    cases.append(_mk_case("changelog_roundtrip",
                          all(_roundtrip_ok(e, ChangeLogEntry) for e in clog), True))
    bad_clog = [ChangeLogEntry.from_dict(clog[0].to_dict())]
    bad_clog[0].related_disagreement_ids = ["NO-CASE"]
    cases.append(_mk_case("changelog_detects_bad_related",
                          changelog_related_ids_valid(bad_clog, sample.disagreements), False))

    # --- 渲染产物格式（结构级，真实调用渲染函数） ---
    sample_cov = coverage_map(sample.disagreements, sample.rules)
    md = render_markdown(
        sample, sample_hunks, sample_cov, clog, sample_counts,
        content_fingerprint(sample.v1_manual_lines),
        content_fingerprint(sample.v2_manual_lines),
        [], [], [], [], [],
    )
    cases.append(_mk_case("render_md_header", md.startswith("# 标注手册 2.0.0"), True))
    cases.append(
        _mk_case("render_md_lists_all_cases",
                 all(c.case_id in md for c in sample.disagreements), True)
    )
    cases.append(
        _mk_case("render_md_has_diff_section",
                 "LCS 逐行 diff" in md, True)
    )
    rule_rows = render_rules_csv(sample.rules, sample_cov)
    cases.append(_mk_case("render_rules_csv_count", len(rule_rows), len(sample.rules)))
    cases.append(
        _mk_case("render_rules_csv_fields",
                 all(f in rule_rows[0] for f in CSV_RULE_FIELDS), True)
    )
    case_rows = render_disagreements_csv(sample.disagreements, sample_cov)
    cases.append(_mk_case("render_cases_csv_count", len(case_rows), len(sample.disagreements)))
    cases.append(
        _mk_case("render_cases_csv_fields",
                 all(f in case_rows[0] for f in CSV_CASE_FIELDS), True)
    )
    jsonl_records = render_changelog_records(clog)
    cases.append(_mk_case("render_jsonl_count", len(jsonl_records), len(clog)))
    cases.append(
        _mk_case("render_jsonl_parseable",
                 all(isinstance(json.loads(json.dumps(r, ensure_ascii=False)), dict)
                     for r in jsonl_records), True)
    )
    diff_records = render_diff_records(sample_hunks)
    cases.append(_mk_case("render_diff_records", len(diff_records), len(sample_hunks)))
    cases.append(
        _mk_case("render_diff_roundtrip",
                 all(_roundtrip_ok(DiffHunk.from_dict(r), DiffHunk) for r in diff_records),
                 True)
    )
    verify = render_verification(
        sample, sample_cov, sample_counts, [], [], [], [], True, [], True,
        "ok", "fp1", "fp2", "fp3",
    )
    cases.append(_mk_case("render_verify_ratio", verify["coverage_ratio"], 1.0))
    cases.append(
        _mk_case("render_verify_keys",
                 all(k in verify for k in ("uncovered_disagreements", "change_block_counts",
                                          "v2_content_sha256")), True)
    )

    # --- 聚合：所有自测断言自身必须成立 ---
    cases.append(_mk_case("selftest_case_count_ge_40", len(cases) >= 40, True))
    return cases


def _raises(func: Any, argument: Any) -> bool:
    """自测辅助：调用 func(argument) 是否抛出异常（用于非法输入参考断言）。"""
    try:
        func(argument)
    except Exception:  # noqa: BLE001
        return True
    return False


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step033(Step):
    SPEC_NUM = 33
    requires_human = False
    description = (
        "修订标注手册 v2：LCS 逐行 diff、分歧到规则的双向绑定覆盖率、"
        "变更记录、版本与指纹、冲突重复守恒四要素校验，并多格式渲染"
    )

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.protocol: ProtocolV2 | None = None
        self.hunks: list[DiffHunk] = []
        self.counts: dict[str, int] = {}
        self.coverage: CoverageResult | None = None
        self.changelog: list[ChangeLogEntry] = []
        self.duplicates: list[tuple[str, str, str]] = []
        self.conflicts: list[tuple[str, str, str]] = []
        self.conservation_ok: bool = False
        self.conservation_issues: list[str] = []
        self.version_errors: list[str] = []
        self.four_issues: list[str] = []
        self.schema_errors: list[str] = []
        self.rebuild_ok: bool = False
        self.rebuild_note: str = ""
        self.fp_v1: str = ""
        self.fp_v2: str = ""
        self.fp_object: str = ""
        self.sv1: SemanticVersion | None = None
        self.sv2: SemanticVersion | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_031: dict[str, Any] = {"available": False}
        self.upstream_032: dict[str, Any] = {"available": False}

    def _structural_validate(self) -> None:
        """结构性输入不合规时立即阻塞（区分于内容质量问题由验收判定）。"""
        assert self.protocol is not None
        errors: list[str] = []
        errors.extend(validate_disagreements(self.protocol.disagreements))
        errors.extend(validate_rules(self.protocol.rules))
        errors.extend(
            validate_version(self.protocol.v1_version, self.protocol.v2_version)
        )
        if not is_iso_timestamp(self.protocol.base_timestamp):
            errors.append("base_timestamp 不是合法 ISO 8601 时间戳")
        self.schema_errors = errors
        if errors:
            raise ProtocolInputError(
                "输入材料不满足 033 结构要求，停止产出：\n  - "
                + "\n  - ".join(errors[:12])
            )

    def _compute(self) -> None:
        """把本步科研职责变成可复算的计算，填充全部派生结果。"""
        assert self.protocol is not None
        proto = self.protocol

        # 可选上游纳入数据血缘（缺失不作失败）。
        self.upstream_031 = probe_upstream(self.ctx, 31)
        self.upstream_032 = probe_upstream(self.ctx, 32)

        # 1. v1 -> v2 纯标准库 LCS 逐行 diff。
        self.hunks = group_hunks(
            line_diff(proto.v1_manual_lines, proto.v2_manual_lines)
        )
        self.counts = classify_change_blocks(self.hunks)
        self.rebuild_ok, self.rebuild_note = validate_diff_rebuilds(
            self.hunks, proto.v1_manual_lines, proto.v2_manual_lines
        )

        # 2. 分歧 -> 规则双向绑定与覆盖率。
        self.coverage = coverage_map(proto.disagreements, proto.rules)

        # 3. 变更记录（由规则清单真实派生）。
        self.changelog = build_changelog(proto.rules, proto.base_timestamp)

        # 4. 语义化版本与内容 SHA-256 指纹。
        self.sv1 = parse_semver(proto.v1_version)
        self.sv2 = parse_semver(proto.v2_version)
        self.version_errors = validate_version(proto.v1_version, proto.v2_version)
        self.fp_v1 = content_fingerprint(proto.v1_manual_lines)
        self.fp_v2 = content_fingerprint(proto.v2_manual_lines)
        self.fp_object = object_fingerprint(proto.to_dict())

        # 5. 规则冲突与重复检测。
        self.duplicates = detect_duplicate_rules(proto.rules)
        self.conflicts = detect_conflicting_rules(proto.rules)

        # 6. v1 规则保留/删除守恒。
        self.conservation_ok, self.conservation_issues = check_conservation(
            proto.v1_rules, proto.rules
        )

        # 7. 协议四要素完整性（阈值可被 config 覆盖）。
        min_def = int(self.ctx.config_value(
            "min_definition_chars", MIN_DEFINITION_CHARS))
        min_pos = int(self.ctx.config_value(
            "min_positive_examples", MIN_POSITIVE_EXAMPLES))
        min_neg = int(self.ctx.config_value(
            "min_negative_examples", MIN_NEGATIVE_EXAMPLES))
        min_bnd = int(self.ctx.config_value(
            "min_boundary_rules", MIN_BOUNDARY_RULES))
        self.four_issues = validate_four_elements(
            proto.tags, min_def, min_pos, min_neg, min_bnd
        )

    def _write(self) -> list[Any]:
        """写主产物 + 结构化 JSON + CSV + JSONL + diff + 自测 + 核验记录。"""
        assert self.protocol is not None
        assert self.coverage is not None
        proto = self.protocol
        store = self.store
        self.selftest_results = self_test()
        written: list[Any] = []

        md_text = render_markdown(
            proto, self.hunks, self.coverage, self.changelog, self.counts,
            self.fp_v1, self.fp_v2, self.version_errors, self.four_issues,
            self.duplicates, self.conflicts, self.conservation_issues,
        )
        written.append(store.write_text(ARTIFACT_MD, md_text))

        protocol_doc = {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            "protocol": proto.to_dict(),
            "v2_manual_lines": list(proto.v2_manual_lines),
            "content_sha256": self.fp_v2,
            "v1_content_sha256": self.fp_v1,
            "coverage": self.coverage.to_dict(),
            "change_block_counts": dict(self.counts),
            "version": {"v1": str(self.sv1), "v2": str(self.sv2)},
        }
        written.append(store.write_json(ARTIFACT_JSON, protocol_doc))

        written.append(store.write_csv(
            ARTIFACT_RULES_CSV,
            render_rules_csv(proto.rules, self.coverage),
            fieldnames=CSV_RULE_FIELDS,
        ))
        written.append(store.write_csv(
            ARTIFACT_DISAGREEMENTS_CSV,
            render_disagreements_csv(proto.disagreements, self.coverage),
            fieldnames=CSV_CASE_FIELDS,
        ))
        written.append(store.write_jsonl(
            ARTIFACT_CHANGELOG, render_changelog_records(self.changelog)
        ))
        written.append(store.write_json(ARTIFACT_DIFF, {
            "algorithm": "standard-library-lcs-line-diff",
            "v1_line_count": len(proto.v1_manual_lines),
            "v2_line_count": len(proto.v2_manual_lines),
            "counts": dict(self.counts),
            "rebuild_ok": self.rebuild_ok,
            "rebuild_note": self.rebuild_note,
            "hunks": render_diff_records(self.hunks),
        }))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        written.append(store.write_json(
            ARTIFACT_VERIFY,
            render_verification(
                proto, self.coverage, self.counts, self.version_errors,
                self.four_issues, self.duplicates, self.conflicts,
                self.conservation_ok, self.conservation_issues,
                self.rebuild_ok, self.rebuild_note,
                self.fp_v1, self.fp_v2, self.fp_object,
            ),
        ))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self.protocol = load_protocol(self.ctx)
        self._structural_validate()
        self._compute()
        written = self._write()
        assert self.protocol is not None
        assert self.coverage is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "tag_count": len(self.protocol.tags),
                "rule_count": len(self.protocol.rules),
                "disagreement_count": len(self.protocol.disagreements),
                "uncovered_disagreements": list(self.coverage.uncovered),
                "coverage_ratio": self.coverage.coverage_ratio,
                "bidirectional_consistent": self.coverage.bidirectional_consistent,
                "changelog_count": len(self.changelog),
                "change_block_counts": dict(self.counts),
                "duplicate_rule_pairs": len(self.duplicates),
                "conflict_rule_pairs": len(self.conflicts),
                "conservation_ok": self.conservation_ok,
                "four_element_issues": len(self.four_issues),
                "diff_rebuild_ok": self.rebuild_ok,
                "v1_version": str(self.sv1),
                "v2_version": str(self.sv2),
                "v2_content_sha256": self.fp_v2,
                "self_test_passed": sum(
                    1 for c in self.selftest_results if c["passed"]
                ),
                "self_test_total": len(self.selftest_results),
                "upstream_031_available": self.upstream_031.get("available", False),
                "upstream_032_available": self.upstream_032.get("available", False),
                "data_origin": self.protocol.data_origin,
            },
            note=(
                "分歧案例与 v2 规则来自输入材料；程序完成 LCS 逐行 diff、"
                "双向绑定覆盖率、变更记录、版本与指纹、冲突重复守恒四要素校验"
            ),
        )

    def _checks(self) -> list[Check]:
        """本步自定义验收断言（>=10 条，全部基于产物内容或真实复算）。"""
        proto = self.protocol
        checks: list[Check] = []
        if proto is None or self.coverage is None:
            return [
                Check("protocol_loaded", False, "修订协议未装载", ARTIFACT_MD)
            ]

        # 1. 每条分歧案例在 v2 中有对应规则（覆盖率 = 100%）。
        checks.append(Check(
            "every_disagreement_has_rule",
            not self.coverage.uncovered and self.coverage.coverage_ratio == 1.0,
            f"分歧 {len(proto.disagreements)} 条，未覆盖 "
            f"{self.coverage.uncovered or '无'}，覆盖率 {self.coverage.coverage_ratio:.4f}",
            ARTIFACT_MD,
        ))

        # 2. 双向绑定一致（resolved_by 与 addresses 互相声明）。
        checks.append(Check(
            "bidirectional_binding_consistent",
            self.coverage.bidirectional_consistent and not self.coverage.mismatches,
            "双向绑定异常：" + ("; ".join(self.coverage.mismatches) or "无"),
            ARTIFACT_JSON,
        ))

        # 3. 版本变更记录在案：changelog 条数与字段完整性、关联 ID 有效。
        changelog_ok = (
            len(self.changelog) == len(proto.rules)
            and all(e.fields_complete() for e in self.changelog)
            and changelog_related_ids_valid(self.changelog, proto.disagreements)
        )
        checks.append(Check(
            "change_log_recorded",
            changelog_ok,
            f"变更记录 {len(self.changelog)} 条，字段齐全="
            f"{all(e.fields_complete() for e in self.changelog)}",
            ARTIFACT_CHANGELOG,
        ))

        # 4. 版本变更记录在案（对应验收标准后半句）：语义化版本提升。
        checks.append(Check(
            "version_semver_incremented",
            not self.version_errors
            and self.sv1 is not None
            and self.sv2 is not None
            and compare_semver(self.sv2, self.sv1) > 0,
            f"v1={self.sv1} -> v2={self.sv2}；问题="
            f"{'; '.join(self.version_errors) or '无'}",
            ARTIFACT_JSON,
        ))

        # 5. 内容 SHA-256 指纹可由产物内容复算一致。
        doc = self.store.read_json(ARTIFACT_JSON) if self.store.exists(ARTIFACT_JSON) else {}
        recomputed = content_fingerprint(doc.get("v2_manual_lines", []))
        checks.append(Check(
            "content_fingerprint_matches",
            bool(doc) and doc.get("content_sha256") == recomputed
            and recomputed == self.fp_v2,
            f"产物指纹 {doc.get('content_sha256', '缺失')} / 复算 {recomputed}",
            ARTIFACT_JSON,
        ))

        # 6. 规则冲突检测为零。
        checks.append(Check(
            "no_rule_conflicts",
            not self.conflicts,
            f"冲突规则对 {len(self.conflicts)} 个",
            ARTIFACT_VERIFY,
        ))

        # 7. 规则重复检测为零。
        checks.append(Check(
            "no_duplicate_rules",
            not self.duplicates,
            f"重复规则对 {len(self.duplicates)} 个",
            ARTIFACT_VERIFY,
        ))

        # 8. v1 规则保留/删除守恒成立。
        checks.append(Check(
            "v1_rule_conservation_holds",
            self.conservation_ok and not self.conservation_issues,
            "守恒问题：" + ("; ".join(self.conservation_issues) or "无"),
            ARTIFACT_VERIFY,
        ))

        # 9. 协议四要素完整性（承 031）。
        checks.append(Check(
            "four_elements_complete",
            not self.four_issues and len(proto.tags) > 0,
            "四要素问题：" + ("; ".join(self.four_issues) or "无"),
            ARTIFACT_MD,
        ))

        # 10. LCS 逐行 diff 可无损重建 v1/v2。
        checks.append(Check(
            "lcs_diff_rebuilds_both_versions",
            self.rebuild_ok,
            self.rebuild_note,
            ARTIFACT_DIFF,
        ))

        # 11. 新增/删除/修改三类块均存在。
        checks.append(Check(
            "lcs_diff_has_all_change_blocks",
            self.counts.get("insert", 0) >= 1
            and self.counts.get("delete", 0) >= 1
            and self.counts.get("modify", 0) >= 1,
            "块统计：" + ", ".join(
                f"{k}={self.counts.get(k, 0)}" for k in HUNK_OPS
            ),
            ARTIFACT_DIFF,
        ))

        # 12. 主产物 Markdown 逐条列出全部分歧案例 ID。
        md_text = self.store.read_text(ARTIFACT_MD) if self.store.exists(ARTIFACT_MD) else ""
        checks.append(Check(
            "markdown_lists_all_disagreements",
            bool(md_text)
            and all(c.case_id in md_text for c in proto.disagreements),
            f"Markdown 字节 {len(md_text)}，含全部 {len(proto.disagreements)} 个案例 ID",
            ARTIFACT_MD,
        ))

        # 13. 结构化 JSON 往返一致（读回产物中的 protocol 再重建）。
        roundtrip_ok = bool(doc) and (
            ProtocolV2.from_dict(doc.get("protocol", {})).to_dict()
            == proto.to_dict()
        )
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "protocol 对象 JSON 往返一致",
            ARTIFACT_JSON,
        ))

        # 14. 规则 CSV 可被标准解析器读回且行数、字段齐全。
        csv_rows = (
            io.read_csv(self.store.resolve(ARTIFACT_RULES_CSV))
            if self.store.exists(ARTIFACT_RULES_CSV) else []
        )
        checks.append(Check(
            "rules_csv_wellformed",
            len(csv_rows) == len(proto.rules)
            and all(f in csv_rows[0] for f in CSV_RULE_FIELDS) if csv_rows else False,
            f"CSV 行数 {len(csv_rows)} / 规则数 {len(proto.rules)}",
            ARTIFACT_RULES_CSV,
        ))

        # 15. changelog JSONL 可被标准解析器读回且字段、条数齐全。
        jsonl_rows = (
            io.read_jsonl(self.store.resolve(ARTIFACT_CHANGELOG))
            if self.store.exists(ARTIFACT_CHANGELOG) else []
        )
        jsonl_ok = (
            len(jsonl_rows) == len(self.changelog)
            and all(all(f in row for f in CHANGELOG_FIELDS) for row in jsonl_rows)
        )
        checks.append(Check(
            "changelog_jsonl_wellformed",
            jsonl_ok,
            f"JSONL 行数 {len(jsonl_rows)} / changelog {len(self.changelog)}",
            ARTIFACT_CHANGELOG,
        ))

        # 16. 内嵌自测全部通过。
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST,
        ))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step033


# ---------------------------------------------------------------------------
# 10. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 033 annotation_protocol_v2：标注手册 v2 修订与 LCS 逐行 diff"
    )
    parser.add_argument(
        "--self-test", action="store_true", help="运行本模块内置的确定性自测"
    )
    parser.add_argument(
        "--selftest", action="store_true",
        help="用 selftest_inputs 的合成材料执行整步",
    )
    parser.add_argument(
        "--list-tests", action="store_true", help="列出全部内置自测名称"
    )
    args = parser.parse_args(argv)

    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [c for c in cases if not c["passed"]]
        for case in failed:
            print(
                f"FAIL {case['name']}: actual={case['actual']!r} "
                f"expected={case['expected']!r}"
            )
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
