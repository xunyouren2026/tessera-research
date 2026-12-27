# -*- coding: utf-8 -*-
"""步骤 049/100 · eval_set_annotation（评估集人工标注 v1）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 人工标注评估集
    输入  : 048（评估集原始样本）+ 研究者录入的标注手册、标注者、标注记录
    输出  : 标注结果 v1
    产物  : outputs/049_annotations_v1.json
    验收  : 标注者按手册执行；歧义样本单独队列

本模块把"评估集标注"变成一件真实、有限、可复算、可核验的软件工作：
把样本集、标注手册、标注者名册、逐条标注记录结构化，逐条校验标注是否
**按手册执行**（每条标注必须声明所依据的手册规则 ID，且规则必须真实存在于
输入手册中；手册版本必须与标注所用版本一致），再依据可解释的判定把标注
分流为"已决标注"与独立的"歧义队列"，并做互斥、并集守恒、覆盖度、统计与
多格式渲染。

它明确不做、也绝不伪装做的事：
    * 不代替研究者/标注者产生任何标签、置信度或依据引用。所有 label、
      rule_refs、confidence、evidence_ref 必须来自 ``inputs/049_input.json``，
      缺输入即由框架抛 EvidenceError 阻塞，程序不代填、不臆造标注内容。
    * 不替人裁决歧义样本。被判定为歧义的样本进入 ``ambiguity_queue``，状态
      固定为 ``pending_adjudication``，``resolution`` 留空，交由后续步骤
      （050 独立标注 / 051 金标准裁决）处理；程序只做识别与隔离。
    * 不把"格式合法"说成"标注正确"。离线校验只确认规则引用可解析、版本
      一致、标签在枚举内、标注者身份合规、时间顺序自洽，不评价标注对错。
    * 不把自检合成材料冒充真实数据：selftest 模式每个产物都携带
      ``data_origin=SYNTHETIC_SELFTEST`` 与规定 notice 标记。

真实实现要点：
    * 标注记录 schema：样本 ID / 标签 / 标注者 ID / 手册版本 / 时间戳 /
      依据引用 / 依据规则 ID 列表 / 置信 / 状态 / 录入序号 / 闭环轨迹。
    * 按手册执行校验：悬空规则 ID 判定为不合格；手册版本一致性校验。
    * 歧义识别：低置信阈值、多规则命中、规则标签冲突、标注者主动标记
      四类可解释信号，每条队列项附带触发证据。
    * 队列与已决标注互斥，二者并集守恒覆盖全部样本；逐样本恰好一条终态。
    * 标注者身份与独立性：注册、活跃、受训版本、回避约束、单标注者。
    * 标签枚举合法性、时间戳与录入顺序校验、逐样本覆盖度。
    * 标注统计与分布：标签分布/熵、置信分位数、Wilson 比例区间、歧义率。
    * 手册版本指纹：对规范化手册做 SHA-256，可复算、可比对。
    * 多格式渲染：JSON 主产物 + 明细 CSV/JSONL + 队列 CSV + Markdown +
      统计 JSON + 核验 JSON + 自测 JSON。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；
文本规范化、编辑距离、误差函数/正态 CDF 与分位数、线性插值分位数、信息熵、
Wilson 区间、时间戳解析、指纹、校验、分类、统计、渲染、自测均在本文件内
真实实现，可直接单跑：

    python 049_eval_set_annotation/s049_eval_set_annotation.py --self-test
    python 049_eval_set_annotation/s049_eval_set_annotation.py --selftest
    python -m research_agent run 049 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（049_eval_set_annotation/），不是 Python 包。
# 加入项目根，使 `python 049_eval_set_annotation/s049_eval_set_annotation.py
# --self-test` 独立运行时仍能导入 research_agent 框架。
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

STEP_NUM = 49
SLUG = "eval_set_annotation"

INPUT_NAME = "049_input"

ARTIFACT_MAIN = "049_annotations_v1.json"           # 主产物（spec.artifact_rel）
ARTIFACT_DETAIL = "049_annotations_detail.json"     # 结构化 JSON（往返校验）
ARTIFACT_CSV = "049_annotations.csv"                # 逐标注明细 CSV
ARTIFACT_JSONL = "049_annotations.jsonl"            # 逐标注明细 JSONL
ARTIFACT_QUEUE_CSV = "049_ambiguity_queue.csv"      # 歧义队列单独明细
ARTIFACT_MD = "049_annotations_v1.md"               # Markdown 报告
ARTIFACT_STATISTICS = "049_statistics.json"         # 标注统计与分布
ARTIFACT_VERIFICATION = "049_verification.json"     # 校验与核验记录
ARTIFACT_SELFTEST = "049_self_test.json"            # 内嵌自测结果

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 方法学参数默认值；全部可被 ctx.config_value() 覆盖，也可在输入材料的
# config_override 中按同名键覆盖。
DEFAULT_CONFIG: dict[str, Any] = {
    "confidence_threshold": 0.65,       # 置信低于此值判为低置信歧义
    "multi_rule_threshold": 2,          # 单条标注援引规则数 >= 此值判为多规则命中
    "future_tolerance_seconds": 0,      # 时间戳允许晚于参考时刻的秒数
    "min_evidence_chars": 1,            # 依据引用最小字符数
}

# 允许的状态与歧义原因枚举。
SUBMISSION_STATUSES = frozenset({"submitted", "flagged", "revised"})
AMBIGUITY_REASONS = (
    "low_confidence",        # 置信度低于阈值
    "multi_rule_hit",        # 单条标注援引多条规则
    "rule_label_conflict",   # 援引规则的预期标签互相冲突，或与标注标签不符
    "annotator_flag",        # 标注者主动标记需裁决
)
TERMINAL_STATES = frozenset({"decided", "queued"})
COMPLIANCE_STATES = frozenset({"compliant", "noncompliant"})
QUEUE_STATUS = "pending_adjudication"

# 主产物必备顶层键，用于 schema 完整性断言。
REQUIRED_MAIN_KEYS = (
    "step", "slug", "spec_duty", "spec_acceptance", "generated_at",
    "data_origin", "notice", "project_title", "reference_time",
    "manual_fingerprint", "summary", "conservation",
    "decided_annotations", "ambiguity_queue", "validation",
    "ambiguity_policy", "lifecycle",
)

ANNOTATION_CSV_FIELDS = (
    "annotation_id", "sample_id", "label", "annotator_id", "manual_version",
    "timestamp", "sequence", "rule_refs", "evidence_ref", "confidence",
    "submitted_status", "compliance_status", "terminal_state", "reasons",
)
QUEUE_CSV_FIELDS = (
    "sample_id", "annotation_id", "label", "annotator_id", "manual_version",
    "confidence", "rule_refs", "reasons", "status", "resolution", "queued_at",
)

WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
UTC_DECL_RE = re.compile(r"(?:Z|[+-]00:00|UTC)$", re.IGNORECASE)
RULE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[+-][A-Za-z0-9_.-]+)?$")
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"}
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class ManualSchemaError(ValueError):
    """标注手册结构不合规（缺规则、规则 ID 重复、预期标签越界等）。"""


class AnnotationSchemaError(ValueError):
    """标注记录不合规或整步验收阻塞（悬空规则、版本不一致、违反守恒）。"""


class AnnotatorIdentityError(ValueError):
    """标注者身份/独立性校验失败（未注册、未受训、回避约束冲突）。"""


class TimestampError(ValueError):
    """时间戳无法解析为带时区的 UTC 时间，或顺序不自洽。"""


class ConfigError(ValueError):
    """方法学参数覆盖值非法。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过（仅用于独立 CLI 提示，不参与验收判定）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class SchemaIssue:
    """一条校验问题；error 级会阻塞整步产出。"""

    path: str
    message: str
    severity: str = "error"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message,
                "severity": self.severity}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(path=str(payload.get("path", "")),
                   message=str(payload.get("message", "")),
                   severity=str(payload.get("severity", "error")))

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class ManualRule:
    """标注手册中的一条规则。expected_label 用于规则冲突判定。"""

    rule_id: str
    description: str = ""
    expected_label: str = ""
    scope: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "description": self.description,
            "expected_label": self.expected_label,
            "scope": self.scope,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManualRule":
        return cls(
            rule_id=str(payload.get("rule_id", "")),
            description=str(payload.get("description", "")),
            expected_label=str(payload.get("expected_label", "")),
            scope=str(payload.get("scope", "")),
        )


@dataclass
class AnnotationManual:
    """标注手册：版本、标签枚举、规则集合。指纹由规范化内容计算。"""

    manual_id: str = ""
    version: str = ""
    effective_from: str = ""
    label_enum: list[str] = field(default_factory=list)
    rules: list[ManualRule] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manual_id": self.manual_id,
            "version": self.version,
            "effective_from": self.effective_from,
            "label_enum": list(self.label_enum),
            "rules": [r.to_dict() for r in self.rules],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationManual":
        raw_rules = payload.get("rules", [])
        if not isinstance(raw_rules, list):
            raise ManualSchemaError("manual.rules 必须是列表")
        return cls(
            manual_id=str(payload.get("manual_id", "")),
            version=str(payload.get("version", "")),
            effective_from=str(payload.get("effective_from", "")),
            label_enum=[str(x) for x in payload.get("label_enum", [])],
            rules=[ManualRule.from_dict(r) if isinstance(r, Mapping)
                   else ManualRule(rule_id=str(r)) for r in raw_rules],
        )

    @property
    def rule_ids(self) -> list[str]:
        return [r.rule_id for r in self.rules]


@dataclass
class Annotator:
    """标注者名册条目：身份、受训版本、活跃状态、独立性分组。"""

    annotator_id: str = ""
    display_name: str = ""
    role: str = ""
    trained_manual_version: str = ""
    active: bool = True
    independence_group: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "annotator_id": self.annotator_id,
            "display_name": self.display_name,
            "role": self.role,
            "trained_manual_version": self.trained_manual_version,
            "active": bool(self.active),
            "independence_group": self.independence_group,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Annotator":
        return cls(
            annotator_id=str(payload.get("annotator_id", "")),
            display_name=str(payload.get("display_name", "")),
            role=str(payload.get("role", "")),
            trained_manual_version=str(payload.get("trained_manual_version", "")),
            active=bool(payload.get("active", True)),
            independence_group=str(payload.get("independence_group", "")),
        )


@dataclass
class EvalSample:
    """一个待标注样本。exclude_annotators 表达独立性回避约束。"""

    sample_id: str = ""
    content: str = ""
    source_ref: str = ""
    exclude_annotators: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "content": self.content,
            "source_ref": self.source_ref,
            "exclude_annotators": list(self.exclude_annotators),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvalSample":
        excluded = payload.get("exclude_annotators", [])
        if isinstance(excluded, str):
            excluded = [p.strip() for p in excluded.split(",") if p.strip()]
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            content=str(payload.get("content", "")),
            source_ref=str(payload.get("source_ref", "")),
            exclude_annotators=[str(x) for x in excluded],
        )


@dataclass
class AnnotationRecord:
    """一条标注记录：录入字段 + 程序追加的闭环状态字段。

    录入字段（必须来自输入）：annotation_id / sample_id / label /
    annotator_id / manual_version / timestamp / sequence / rule_refs /
    evidence_ref / confidence / status / ambiguity_flag。
    程序字段（可复算）：compliance_status / terminal_state / decision_trace。
    """

    annotation_id: str = ""
    sample_id: str = ""
    label: str = ""
    annotator_id: str = ""
    manual_version: str = ""
    timestamp: str = ""
    sequence: int = 0
    rule_refs: list[str] = field(default_factory=list)
    evidence_ref: str = ""
    confidence: float = 0.0
    status: str = "submitted"
    ambiguity_flag: bool = False
    compliance_status: str = ""
    terminal_state: str = ""
    decision_trace: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "annotation_id": self.annotation_id,
            "sample_id": self.sample_id,
            "label": self.label,
            "annotator_id": self.annotator_id,
            "manual_version": self.manual_version,
            "timestamp": self.timestamp,
            "sequence": int(self.sequence),
            "rule_refs": list(self.rule_refs),
            "evidence_ref": self.evidence_ref,
            "confidence": float(self.confidence),
            "status": self.status,
            "ambiguity_flag": bool(self.ambiguity_flag),
            "compliance_status": self.compliance_status,
            "terminal_state": self.terminal_state,
            "decision_trace": list(self.decision_trace),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationRecord":
        refs = payload.get("rule_refs", [])
        if isinstance(refs, str):
            refs = [p.strip() for p in refs.split(",") if p.strip()]
        trace = payload.get("decision_trace", [])
        return cls(
            annotation_id=str(payload.get("annotation_id", "")),
            sample_id=str(payload.get("sample_id", "")),
            label=str(payload.get("label", "")),
            annotator_id=str(payload.get("annotator_id", "")),
            manual_version=str(payload.get("manual_version", "")),
            timestamp=str(payload.get("timestamp", "")),
            sequence=int(payload.get("sequence", 0)),
            rule_refs=[str(x) for x in refs],
            evidence_ref=str(payload.get("evidence_ref", "")),
            confidence=float(payload.get("confidence", 0.0)),
            status=str(payload.get("status", "submitted")),
            ambiguity_flag=bool(payload.get("ambiguity_flag", False)),
            compliance_status=str(payload.get("compliance_status", "")),
            terminal_state=str(payload.get("terminal_state", "")),
            decision_trace=[dict(x) for x in trace if isinstance(x, Mapping)],
        )


@dataclass
class AmbiguityVerdict:
    """对单条标注的歧义判定结果：可解释原因 + 触发证据。"""

    sample_id: str = ""
    annotation_id: str = ""
    is_ambiguous: bool = False
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "annotation_id": self.annotation_id,
            "is_ambiguous": bool(self.is_ambiguous),
            "reasons": list(self.reasons),
            "evidence": dict(self.evidence),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AmbiguityVerdict":
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            annotation_id=str(payload.get("annotation_id", "")),
            is_ambiguous=bool(payload.get("is_ambiguous", False)),
            reasons=[str(x) for x in payload.get("reasons", [])],
            evidence=dict(payload.get("evidence", {}) or {}),
        )


@dataclass
class AmbiguityItem:
    """歧义队列项。status 固定为待裁决，resolution 留空，不替人裁决。"""

    sample_id: str = ""
    annotation_id: str = ""
    label: str = ""
    annotator_id: str = ""
    manual_version: str = ""
    confidence: float = 0.0
    rule_refs: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    queued_at: str = ""
    status: str = QUEUE_STATUS
    resolution: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "annotation_id": self.annotation_id,
            "label": self.label,
            "annotator_id": self.annotator_id,
            "manual_version": self.manual_version,
            "confidence": float(self.confidence),
            "rule_refs": list(self.rule_refs),
            "reasons": list(self.reasons),
            "evidence": dict(self.evidence),
            "queued_at": self.queued_at,
            "status": self.status,
            "resolution": self.resolution,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AmbiguityItem":
        return cls(
            sample_id=str(payload.get("sample_id", "")),
            annotation_id=str(payload.get("annotation_id", "")),
            label=str(payload.get("label", "")),
            annotator_id=str(payload.get("annotator_id", "")),
            manual_version=str(payload.get("manual_version", "")),
            confidence=float(payload.get("confidence", 0.0)),
            rule_refs=[str(x) for x in payload.get("rule_refs", [])],
            reasons=[str(x) for x in payload.get("reasons", [])],
            evidence=dict(payload.get("evidence", {}) or {}),
            queued_at=str(payload.get("queued_at", "")),
            status=str(payload.get("status", QUEUE_STATUS)),
            resolution=str(payload.get("resolution", "")),
        )


@dataclass
class AnnotationDataset:
    """本步输入材料的完整结构化容器。"""

    project_title: str = ""
    reference_time: str = ""
    synthetic: bool = False
    notice: str = ""
    data_origin: str = ""
    manual: AnnotationManual = field(default_factory=AnnotationManual)
    annotators: list[Annotator] = field(default_factory=list)
    samples: list[EvalSample] = field(default_factory=list)
    annotations: list[AnnotationRecord] = field(default_factory=list)
    config_override: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "reference_time": self.reference_time,
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
            "data_origin": self.data_origin,
            "manual": self.manual.to_dict(),
            "annotators": [a.to_dict() for a in self.annotators],
            "samples": [s.to_dict() for s in self.samples],
            "annotations": [a.to_dict() for a in self.annotations],
            "config_override": dict(self.config_override),
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationDataset":
        manual_raw = payload.get("manual", {})
        if not isinstance(manual_raw, Mapping):
            raise ManualSchemaError("dataset.manual 必须是对象")
        ann_raw = payload.get("annotators", [])
        sample_raw = payload.get("samples", [])
        record_raw = payload.get("annotations", [])
        return cls(
            project_title=str(payload.get("project_title", "")),
            reference_time=str(payload.get("reference_time", "")),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
            data_origin=str(payload.get("data_origin", "")),
            manual=AnnotationManual.from_dict(manual_raw),
            annotators=[Annotator.from_dict(a) for a in ann_raw],
            samples=[EvalSample.from_dict(s) for s in sample_raw],
            annotations=[AnnotationRecord.from_dict(a) for a in record_raw],
            config_override=dict(payload.get("config_override", {}) or {}),
            config=dict(payload.get("config", {}) or {}),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与相似度（本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格并去除首尾。"""
    return " ".join(str(text).split())


def normalize_id(raw: Any) -> str:
    """标识符规范化：去首尾空白、折叠内部空白；大小写保持不变。"""
    return normalize_whitespace(raw)


def fold_case(text: str) -> str:
    """大小写折叠 + Unicode 正规化，用于不区分大小写的比较。"""
    return unicodedata.normalize("NFKC", str(text)).casefold()


def tokenize(text: str) -> list[str]:
    """按非字母数字切分，返回小写词元列表。"""
    return [t for t in WORD_PATTERN.findall(fold_case(text)) if t]


def slugify(text: str, *, max_length: int = 48) -> str:
    """把任意文本转成 ASCII 短标识，用于报告中的稳定锚点。"""
    folded = fold_case(text)
    ascii_only = folded.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    return (cleaned[:max_length].rstrip("-") or "unnamed")


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（插入/删除/替换代价均为 1）。"""
    a = str(left)
    b = str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def normalized_levenshtein_sim(left: str, right: str) -> float:
    """归一化的编辑相似度，取值 [0,1]：1 - 距离/较长串长度。"""
    a = str(left)
    b = str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def jaccard(left: Iterable[Any], right: Iterable[Any]) -> float:
    """集合 Jaccard 相似度；两空集合视为相同返回 1.0。"""
    a = set(left)
    b = set(right)
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


def token_jaccard(left: str, right: str) -> float:
    """基于词元的 Jaccard 相似度。"""
    return jaccard(tokenize(left), tokenize(right))


# ---------------------------------------------------------------------------
# 4. 数值内核（本文件内联实现，self_test 用已知参考值校验）
# ---------------------------------------------------------------------------


def erf(x: float) -> float:
    """误差函数近似（Abramowitz & Stegun 7.1.26，绝对误差 < 1.5e-7）。

    零点处直接返回数学精确值 0.0，避免多项式近似的浮点残差污染
    normal_cdf(0) 与 normal_ppf(0.5) 的参考值断言。
    """
    value = float(x)
    if value == 0.0:
        return 0.0
    sign = 1.0 if value >= 0 else -1.0
    a = abs(value)
    t = 1.0 / (1.0 + 0.3275911 * a)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    y = 1.0 - poly * math.exp(-a * a)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态分布 CDF：0.5*(1+erf(x/sqrt(2)))。"""
    return 0.5 * (1.0 + erf(float(x) / math.sqrt(2.0)))


def normal_ppf(p: float) -> float:
    """标准正态分位数：在 [-10,10] 上用二分求根解 normal_cdf(x)=p。"""
    prob = float(p)
    if not 0.0 < prob < 1.0:
        raise ValueError("normal_ppf 要求 0 < p < 1")
    lo, hi = -10.0, 10.0
    while hi - lo > 1e-11:
        mid = (lo + hi) / 2.0
        if normal_cdf(mid) < prob:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（type-7，与 numpy 默认一致）；p 裁剪到 [0,1]。"""
    if not values:
        raise ValueError("percentile 需要至少一个数值")
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    prob = clamp(float(p), 0.0, 1.0)
    k = (len(ordered) - 1) * prob
    lower = math.floor(k)
    upper = math.ceil(k)
    if lower == upper:
        return ordered[int(k)]
    return ordered[lower] * (upper - k) + ordered[upper] * (k - lower)


def shannon_entropy(counts: Sequence[float]) -> float:
    """以 bit 为单位的香农熵；忽略非正计数。"""
    total = sum(float(c) for c in counts)
    if total <= 0.0:
        return 0.0
    h = 0.0
    for c in counts:
        value = float(c)
        if value > 0.0:
            prob = value / total
            h -= prob * math.log2(prob)
    return h


def wilson_interval(k: int, n: int, z: float) -> tuple[float, float]:
    """二项比例的 Wilson score 置信区间 (下界, 上界)。"""
    if n <= 0:
        return (0.0, 0.0)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (phat + z2 / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt(
        phat * (1.0 - phat) / n + z2 / (4.0 * n * n)
    )
    return (clamp(center - half, 0.0, 1.0), clamp(center + half, 0.0, 1.0))


def mean(values: Sequence[float]) -> float:
    """算术平均；空序列返回 0.0。"""
    if not values:
        return 0.0
    return sum(float(v) for v in values) / len(values)


def clamp(x: float, lo: float, hi: float) -> float:
    """把数值限制在 [lo, hi] 内。"""
    return max(lo, min(hi, float(x)))


def round6(value: float) -> float:
    """统一保留 6 位小数，供统计字段使用。"""
    return round(float(value), 6)


# ---------------------------------------------------------------------------
# 5. 时间戳、顺序与手册指纹
# ---------------------------------------------------------------------------


def parse_timestamp(value: Any) -> datetime:
    """把 ISO-8601 字符串解析为 tz-aware 的 UTC datetime。

    末尾 Z 转成 +00:00；缺时区或无法解析一律抛 TimestampError。
    """
    text = normalize_whitespace(value)
    if not text:
        raise TimestampError("时间戳为空")
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise TimestampError(f"时间戳无法解析：{text!r}") from exc
    if dt.tzinfo is None:
        raise TimestampError(f"时间戳缺少时区信息：{text!r}")
    return dt.astimezone(timezone.utc)


def timestamp_declares_utc(value: Any) -> bool:
    """时间戳是否明确声明 UTC / 零偏移（用于统一时间基准校验）。"""
    return bool(UTC_DECL_RE.search(normalize_whitespace(value)))


def timestamp_not_after(candidate: Any, reference: Any) -> bool:
    """candidate 是否不晚于 reference（均解析为 UTC）。"""
    return parse_timestamp(candidate) <= parse_timestamp(reference)


def timestamps_non_decreasing(values: Sequence[Any]) -> bool:
    """时间戳序列按给定顺序是否非递减（允许相等）。"""
    parsed = [parse_timestamp(v) for v in values]
    return all(parsed[i] <= parsed[i + 1] for i in range(len(parsed) - 1))


def sequence_strictly_increasing(values: Sequence[int]) -> bool:
    """录入序号是否为严格递增的正整数序列。"""
    if any(int(v) <= 0 for v in values):
        return False
    return all(values[i] < values[i + 1] for i in range(len(values) - 1))


def manual_fingerprint(manual: AnnotationManual) -> str:
    """对规范化手册做 SHA-256，作为手册版本指纹（确定性、可复算）。"""
    return io.sha256_obj(manual.to_dict())


def rule_id_set(manual: AnnotationManual) -> frozenset[str]:
    """手册中全部规则 ID 的集合，用于悬空引用判定。"""
    return frozenset(manual.rule_ids)


def collect_dangling_rule_refs(dataset: AnnotationDataset) -> list[dict[str, str]]:
    """扫描全部标注，收集引用了不存在手册规则的记录（悬空引用）。"""
    known = rule_id_set(dataset.manual)
    dangling: list[dict[str, str]] = []
    for a in dataset.annotations:
        for rid in a.rule_refs:
            if rid not in known:
                dangling.append({
                    "annotation_id": a.annotation_id,
                    "sample_id": a.sample_id,
                    "rule_id": rid,
                })
    return dangling


# ---------------------------------------------------------------------------
# 6. 解析与构造（把输入 dict 变成结构化对象）
# ---------------------------------------------------------------------------


def build_manual(raw: Any) -> AnnotationManual:
    """构造并基本校验标注手册。"""
    if not isinstance(raw, Mapping):
        raise ManualSchemaError("manual 必须是对象")
    label_enum = raw.get("label_enum", [])
    if isinstance(label_enum, str):
        label_enum = [p.strip() for p in label_enum.split(",") if p.strip()]
    if not isinstance(label_enum, list) or not label_enum:
        raise ManualSchemaError("manual.label_enum 必须是非空数组")
    labels = [str(x).strip() for x in label_enum]
    if len(labels) != len(set(labels)):
        raise ManualSchemaError("manual.label_enum 存在重复标签")
    rules_raw = raw.get("rules", [])
    if not isinstance(rules_raw, list) or not rules_raw:
        raise ManualSchemaError("manual.rules 必须是非空数组")
    rules: list[ManualRule] = []
    for index, item in enumerate(rules_raw):
        if not isinstance(item, Mapping):
            raise ManualSchemaError(f"manual.rules[{index}] 必须是对象")
        rules.append(ManualRule(
            rule_id=normalize_id(item.get("rule_id", "")),
            description=normalize_whitespace(item.get("description", "")),
            expected_label=normalize_id(item.get("expected_label", "")),
            scope=normalize_id(item.get("scope", "")),
        ))
    return AnnotationManual(
        manual_id=normalize_id(raw.get("manual_id", "")),
        version=normalize_id(raw.get("version", "")),
        effective_from=normalize_id(raw.get("effective_from", "")),
        label_enum=labels,
        rules=rules,
    )


def build_annotators(raw: Any) -> list[Annotator]:
    """构造标注者名册。"""
    if not isinstance(raw, list):
        raise AnnotatorIdentityError("annotators 必须是数组")
    out: list[Annotator] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise AnnotatorIdentityError(f"annotators[{index}] 必须是对象")
        out.append(Annotator(
            annotator_id=normalize_id(item.get("annotator_id", "")),
            display_name=normalize_whitespace(item.get("display_name", "")),
            role=normalize_id(item.get("role", "")),
            trained_manual_version=normalize_id(
                item.get("trained_manual_version", "")),
            active=bool(item.get("active", True)),
            independence_group=normalize_id(item.get("independence_group", "")),
        ))
    return out


def build_samples(raw: Any) -> list[EvalSample]:
    """构造样本集。"""
    if not isinstance(raw, list):
        raise ManualSchemaError("samples 必须是数组")
    out: list[EvalSample] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ManualSchemaError(f"samples[{index}] 必须是对象")
        excluded = item.get("exclude_annotators", [])
        if isinstance(excluded, str):
            excluded = [p.strip() for p in excluded.split(",") if p.strip()]
        out.append(EvalSample(
            sample_id=normalize_id(item.get("sample_id", "")),
            content=normalize_whitespace(item.get("content", "")),
            source_ref=normalize_id(item.get("source_ref", "")),
            exclude_annotators=[normalize_id(x) for x in excluded],
        ))
    return out


def build_annotation(raw: Any, index: int) -> AnnotationRecord:
    """构造一条标注记录；所有录入字段直接来自输入，不臆造。"""
    if not isinstance(raw, Mapping):
        raise AnnotationSchemaError(f"annotations[{index}] 必须是对象")
    refs = raw.get("rule_refs", [])
    if isinstance(refs, str):
        refs = [p.strip() for p in refs.split(",") if p.strip()]
    try:
        confidence = float(raw.get("confidence", 0.0))
    except (TypeError, ValueError) as exc:
        raise AnnotationSchemaError(
            f"annotations[{index}].confidence 必须是数值") from exc
    try:
        sequence = int(raw.get("sequence", 0))
    except (TypeError, ValueError) as exc:
        raise AnnotationSchemaError(
            f"annotations[{index}].sequence 必须是整数") from exc
    return AnnotationRecord(
        annotation_id=normalize_id(raw.get("annotation_id", "")),
        sample_id=normalize_id(raw.get("sample_id", "")),
        label=normalize_id(raw.get("label", "")),
        annotator_id=normalize_id(raw.get("annotator_id", "")),
        manual_version=normalize_id(raw.get("manual_version", "")),
        timestamp=normalize_id(raw.get("timestamp", "")),
        sequence=sequence,
        rule_refs=[normalize_id(x) for x in refs],
        evidence_ref=normalize_id(raw.get("evidence_ref", "")),
        confidence=confidence,
        status=normalize_id(raw.get("status", "submitted")),
        ambiguity_flag=bool(raw.get("ambiguity_flag", False)),
    )


def merge_config(base: Mapping[str, Any],
                 override: Any) -> dict[str, Any]:
    """把输入级 config_override 按同名键合并，强制保持原类型。"""
    cfg = dict(base)
    if not isinstance(override, Mapping):
        return cfg
    for key in list(cfg):
        if key in override:
            try:
                cfg[key] = type(cfg[key])(override[key])
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"config_override.{key} 类型不合法") from exc
    return cfg


def dataset_from_payload(payload: Mapping[str, Any],
                         config: Mapping[str, Any], *,
                         data_origin: str) -> AnnotationDataset:
    """把输入 dict 变成 AnnotationDataset（不依赖文件，可用于确定性自测）。"""
    override = payload.get("config_override", {})
    cfg = merge_config(config, override)
    annotations_raw = payload.get("annotations", [])
    if not isinstance(annotations_raw, list):
        raise AnnotationSchemaError("annotations 必须是数组")
    return AnnotationDataset(
        project_title=normalize_whitespace(payload.get("project_title", "")),
        reference_time=normalize_id(payload.get("reference_time", "")),
        synthetic=bool(payload.get("synthetic", False)),
        notice=normalize_whitespace(payload.get("notice", "")),
        data_origin=data_origin,
        manual=build_manual(payload.get("manual", {})),
        annotators=build_annotators(payload.get("annotators", [])),
        samples=build_samples(payload.get("samples", [])),
        annotations=[build_annotation(a, i)
                     for i, a in enumerate(annotations_raw)],
        config_override=dict(override) if isinstance(override, Mapping) else {},
        config=cfg,
    )


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "confidence_threshold": float(ctx.config_value(
            "annotation_confidence_threshold",
            DEFAULT_CONFIG["confidence_threshold"])),
        "multi_rule_threshold": int(ctx.config_value(
            "annotation_multi_rule_threshold",
            DEFAULT_CONFIG["multi_rule_threshold"])),
        "future_tolerance_seconds": int(ctx.config_value(
            "annotation_future_tolerance_seconds",
            DEFAULT_CONFIG["future_tolerance_seconds"])),
        "min_evidence_chars": int(ctx.config_value(
            "annotation_min_evidence_chars",
            DEFAULT_CONFIG["min_evidence_chars"])),
    }


def load_annotation_dataset(ctx: Any,
                            config: Mapping[str, Any]) -> AnnotationDataset:
    """装载真实录入材料；缺输入由框架抛 EvidenceError 阻塞，不兜底。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, dict):
        raise AnnotationSchemaError("049_input.json 顶层必须是对象")
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return dataset_from_payload(payload, config, data_origin=origin)


# ---------------------------------------------------------------------------
# 7. 按手册执行校验 / 身份独立性 / 标签 / 时间戳 / 覆盖度
# ---------------------------------------------------------------------------


def validate_manual(manual: AnnotationManual) -> list[SchemaIssue]:
    """校验手册自身：版本、规则 ID、预期标签越界、规则 ID 唯一。"""
    issues: list[SchemaIssue] = []
    if not manual.manual_id:
        issues.append(SchemaIssue("manual.manual_id", "手册 ID 为空"))
    if not SEMVER_RE.match(manual.version):
        issues.append(SchemaIssue("manual.version",
                                  "手册版本不符合语义化版本格式"))
    if not manual.rules:
        issues.append(SchemaIssue("manual.rules", "手册无规则"))
        return issues
    labels = set(manual.label_enum)
    seen: set[str] = set()
    for index, rule in enumerate(manual.rules):
        path = f"manual.rules[{index}]"
        if not rule.rule_id or not RULE_ID_RE.match(rule.rule_id):
            issues.append(SchemaIssue(f"{path}.rule_id", "规则 ID 为空或非法"))
        if rule.rule_id in seen:
            issues.append(SchemaIssue(f"{path}.rule_id", "规则 ID 重复"))
        seen.add(rule.rule_id)
        if rule.expected_label not in labels:
            issues.append(SchemaIssue(
                f"{path}.expected_label", "规则预期标签不在标签枚举内"))
    return issues


def _annotator_map(dataset: AnnotationDataset) -> dict[str, Annotator]:
    return {a.annotator_id: a for a in dataset.annotators}


def _sample_map(dataset: AnnotationDataset) -> dict[str, EvalSample]:
    return {s.sample_id: s for s in dataset.samples}


def validate_annotation(annotation: AnnotationRecord, *,
                        index: int,
                        manual: AnnotationManual,
                        annotator_map: Mapping[str, Annotator],
                        sample_map: Mapping[str, EvalSample],
                        rule_ids: frozenset[str],
                        reference_dt: datetime,
                        config: Mapping[str, Any]) -> list[SchemaIssue]:
    """逐条校验一条标注是否按手册执行、身份独立、时间自洽。"""
    issues: list[SchemaIssue] = []
    base = f"annotations[{index}]"
    if not annotation.annotation_id:
        issues.append(SchemaIssue(f"{base}.annotation_id", "标注 ID 为空"))
    if annotation.sample_id not in sample_map:
        issues.append(SchemaIssue(f"{base}.sample_id",
                                  "标注引用了不存在的样本"))
    # 按手册执行：必须声明依据规则，且规则必须存在于输入手册中（悬空即不合格）。
    if not annotation.rule_refs:
        issues.append(SchemaIssue(f"{base}.rule_refs",
                                  "未声明所依据的手册规则 ID"))
    for ref in annotation.rule_refs:
        if ref not in rule_ids:
            issues.append(SchemaIssue(
                f"{base}.rule_refs", f"悬空规则引用 {ref!r}（手册中不存在）"))
    # 手册版本与标注所用版本一致性。
    if annotation.manual_version != manual.version:
        issues.append(SchemaIssue(
            f"{base}.manual_version",
            f"标注所用版本 {annotation.manual_version!r} 与手册版本 "
            f"{manual.version!r} 不一致"))
    # 标签枚举合法性。
    if annotation.label not in set(manual.label_enum):
        issues.append(SchemaIssue(f"{base}.label", "标签不在手册标签枚举内"))
    # 依据引用。
    if len(annotation.evidence_ref) < int(config["min_evidence_chars"]):
        issues.append(SchemaIssue(f"{base}.evidence_ref", "依据引用为空或过短"))
    # 置信范围。
    if not (0.0 <= annotation.confidence <= 1.0):
        issues.append(SchemaIssue(f"{base}.confidence", "置信度越出 [0,1]"))
    # 状态合法性。
    if annotation.status not in SUBMISSION_STATUSES:
        issues.append(SchemaIssue(f"{base}.status", "提交状态不在允许枚举内"))
    # 标注者身份与独立性。
    annotator = annotator_map.get(annotation.annotator_id)
    if annotator is None:
        issues.append(SchemaIssue(f"{base}.annotator_id",
                                  "标注者未在名册注册"))
    else:
        if not annotator.active:
            issues.append(SchemaIssue(f"{base}.annotator_id",
                                      "标注者已停用"))
        if annotator.trained_manual_version != manual.version:
            issues.append(SchemaIssue(
                f"{base}.annotator_id",
                "标注者受训手册版本与当前手册版本不一致"))
        sample = sample_map.get(annotation.sample_id)
        if sample is not None and annotation.annotator_id \
                in sample.exclude_annotators:
            issues.append(SchemaIssue(
                f"{base}.annotator_id", "标注者命中该样本的回避约束，独立性冲突"))
    # 时间戳：可解析、明确 UTC、不晚于参考时刻（含容差）。
    try:
        dt = parse_timestamp(annotation.timestamp)
    except TimestampError as exc:
        issues.append(SchemaIssue(f"{base}.timestamp", str(exc)))
    else:
        if not timestamp_declares_utc(annotation.timestamp):
            issues.append(SchemaIssue(f"{base}.timestamp",
                                      "时间戳未明确声明 UTC 基准"))
        tolerance = timedelta(seconds=int(config["future_tolerance_seconds"]))
        if dt > reference_dt + tolerance:
            issues.append(SchemaIssue(f"{base}.timestamp",
                                      "时间戳晚于参考时刻"))
    return issues


def validate_dataset(dataset: AnnotationDataset,
                     config: Mapping[str, Any]) -> list[SchemaIssue]:
    """把 049 验收标准转成逐条 schema 校验，返回问题清单。"""
    issues: list[SchemaIssue] = list(validate_manual(dataset.manual))
    annotator_map = _annotator_map(dataset)
    sample_map = _sample_map(dataset)
    rule_ids = rule_id_set(dataset.manual)
    try:
        reference_dt = parse_timestamp(dataset.reference_time) \
            if dataset.reference_time else datetime.now(timezone.utc)
    except TimestampError as exc:
        issues.append(SchemaIssue("reference_time", str(exc)))
        reference_dt = datetime.now(timezone.utc)

    # 名册唯一性。
    annotator_ids = [a.annotator_id for a in dataset.annotators]
    if len(annotator_ids) != len(set(annotator_ids)):
        issues.append(SchemaIssue("annotators", "标注者 ID 重复"))
    # 样本唯一性。
    sample_ids = [s.sample_id for s in dataset.samples]
    if len(sample_ids) != len(set(sample_ids)):
        issues.append(SchemaIssue("samples", "样本 ID 重复"))

    seen_annotation_ids: set[str] = set()
    seen_sample_refs: list[str] = []
    sequences: list[int] = []
    timestamps: list[str] = []
    for index, annotation in enumerate(dataset.annotations):
        issues.extend(validate_annotation(
            annotation, index=index, manual=dataset.manual,
            annotator_map=annotator_map, sample_map=sample_map,
            rule_ids=rule_ids, reference_dt=reference_dt, config=config))
        if annotation.annotation_id in seen_annotation_ids:
            issues.append(SchemaIssue(f"annotations[{index}].annotation_id",
                                      "标注 ID 重复"))
        seen_annotation_ids.add(annotation.annotation_id)
        seen_sample_refs.append(annotation.sample_id)
        sequences.append(annotation.sequence)
        timestamps.append(annotation.timestamp)

    # 逐样本覆盖度：每个样本恰好一条标注。
    if seen_sample_refs:
        counts: dict[str, int] = {}
        for sid in seen_sample_refs:
            counts[sid] = counts.get(sid, 0) + 1
        duplicated = sorted(sid for sid, cnt in counts.items() if cnt > 1)
        if duplicated:
            issues.append(SchemaIssue("annotations",
                                      f"样本被重复标注：{duplicated}"))
        missing = sorted(set(sample_ids) - set(seen_sample_refs))
        if missing:
            issues.append(SchemaIssue("annotations",
                                      f"样本缺少标注：{missing}"))
        extra = sorted(set(seen_sample_refs) - set(sample_ids))
        if extra:
            issues.append(SchemaIssue("annotations",
                                      f"标注引用了样本集之外的 ID：{extra}"))
    else:
        issues.append(SchemaIssue("annotations", "标注记录为空"))

    # 录入顺序与时间戳顺序。
    if sequences and not sequence_strictly_increasing(sequences):
        issues.append(SchemaIssue("annotations.sequence",
                                  "录入序号不是严格递增的正整数序列"))
    if timestamps:
        try:
            if not timestamps_non_decreasing(timestamps):
                issues.append(SchemaIssue("annotations.timestamp",
                                          "时间戳顺序非单调"))
        except TimestampError as exc:
            issues.append(SchemaIssue("annotations.timestamp", str(exc)))
    return issues


# ---------------------------------------------------------------------------
# 8. 歧义识别、分类分流与守恒
# ---------------------------------------------------------------------------


def detect_ambiguity(annotation: AnnotationRecord, *,
                     rule_map: Mapping[str, ManualRule],
                     config: Mapping[str, Any]) -> AmbiguityVerdict:
    """依据四类可解释信号判定单条标注是否歧义。

    low_confidence      : 置信度低于阈值；
    multi_rule_hit      : 单条标注援引规则数达到多规则阈值；
    rule_label_conflict : 援引规则的预期标签互相冲突，或不含标注标签；
    annotator_flag      : 标注者主动标记（status=flagged 或 ambiguity_flag）。
    """
    reasons: list[str] = []
    evidence: dict[str, Any] = {}

    threshold = float(config["confidence_threshold"])
    if annotation.confidence < threshold:
        reasons.append("low_confidence")
        evidence["confidence"] = annotation.confidence
        evidence["confidence_threshold"] = threshold

    multi_threshold = int(config["multi_rule_threshold"])
    if len(annotation.rule_refs) >= multi_threshold:
        reasons.append("multi_rule_hit")
        evidence["rule_count"] = len(annotation.rule_refs)
        evidence["multi_rule_threshold"] = multi_threshold
        evidence["rule_refs"] = list(annotation.rule_refs)

    expected_labels = {
        rule_map[rid].expected_label
        for rid in annotation.rule_refs
        if rid in rule_map
    }
    if len(expected_labels) > 1 or (
            expected_labels and annotation.label not in expected_labels):
        reasons.append("rule_label_conflict")
        evidence["expected_labels"] = sorted(expected_labels)
        evidence["annotated_label"] = annotation.label

    if annotation.status == "flagged" or annotation.ambiguity_flag:
        reasons.append("annotator_flag")
        evidence["submitted_status"] = annotation.status
        evidence["ambiguity_flag"] = annotation.ambiguity_flag

    ordered = [r for r in AMBIGUITY_REASONS if r in reasons]
    return AmbiguityVerdict(
        sample_id=annotation.sample_id,
        annotation_id=annotation.annotation_id,
        is_ambiguous=bool(ordered),
        reasons=ordered,
        evidence=evidence,
    )


def classify_annotations(dataset: AnnotationDataset,
                         config: Mapping[str, Any], *,
                         generated_at: str,
                         fingerprint: str
                         ) -> tuple[list[AnnotationRecord],
                                    list[AmbiguityItem],
                                    list[AmbiguityVerdict]]:
    """把每条标注分流为已决标注或独立歧义队列，并写闭环轨迹。

    已决标注全部通过手册合规校验；歧义样本进入独立队列，状态固定为
    ``pending_adjudication``，不混入已决集合、不替人裁决。
    """
    rule_map = {r.rule_id: r for r in dataset.manual.rules}
    decided: list[AnnotationRecord] = []
    queue: list[AmbiguityItem] = []
    verdicts: list[AmbiguityVerdict] = []
    for annotation in dataset.annotations:
        verdict = detect_ambiguity(annotation, rule_map=rule_map,
                                   config=config)
        verdicts.append(verdict)
        annotation.compliance_status = "compliant"
        annotation.decision_trace = [
            {"stage": "submitted", "ts": annotation.timestamp,
             "outcome": annotation.status},
            {"stage": "manual_validated", "ts": generated_at,
             "outcome": "compliant", "rule_refs": list(annotation.rule_refs),
             "manual_version": annotation.manual_version,
             "manual_fingerprint": fingerprint},
        ]
        if verdict.is_ambiguous:
            annotation.terminal_state = "queued"
            annotation.decision_trace.append({
                "stage": "classified", "ts": generated_at,
                "outcome": "queued", "reasons": list(verdict.reasons),
            })
            queue.append(AmbiguityItem(
                sample_id=annotation.sample_id,
                annotation_id=annotation.annotation_id,
                label=annotation.label,
                annotator_id=annotation.annotator_id,
                manual_version=annotation.manual_version,
                confidence=annotation.confidence,
                rule_refs=list(annotation.rule_refs),
                reasons=list(verdict.reasons),
                evidence=dict(verdict.evidence),
                queued_at=generated_at,
                status=QUEUE_STATUS,
                resolution="",
            ))
        else:
            annotation.terminal_state = "decided"
            annotation.decision_trace.append({
                "stage": "classified", "ts": generated_at,
                "outcome": "decided", "reasons": [],
            })
            decided.append(annotation)
    return decided, queue, verdicts


def conservation_check(dataset: AnnotationDataset,
                       decided: Sequence[AnnotationRecord],
                       queue: Sequence[AmbiguityItem]) -> dict[str, Any]:
    """校验队列与已决集合互斥、并集守恒覆盖全部样本。"""
    decided_ids = [a.sample_id for a in decided]
    queue_ids = [q.sample_id for q in queue]
    sample_ids = [s.sample_id for s in dataset.samples]
    annotation_ids = [a.sample_id for a in dataset.annotations]
    dset, qset = set(decided_ids), set(queue_ids)
    disjoint = dset.isdisjoint(qset)
    union_samples = (dset | qset) == set(sample_ids)
    union_annotations = (dset | qset) == set(annotation_ids)
    count_ok = (len(decided_ids) + len(queue_ids)
                == len(annotation_ids) == len(sample_ids))
    checks = {
        "disjoint": disjoint,
        "no_duplicate_decided": len(decided_ids) == len(dset),
        "no_duplicate_queue": len(queue_ids) == len(qset),
        "union_equals_samples": union_samples,
        "union_equals_annotations": union_annotations,
        "count_conserved": count_ok,
    }
    return {
        "decided_count": len(decided_ids),
        "queue_count": len(queue_ids),
        "annotation_count": len(annotation_ids),
        "sample_count": len(sample_ids),
        **checks,
        "complete": all(checks.values()),
    }


# ---------------------------------------------------------------------------
# 9. 标注统计与分布
# ---------------------------------------------------------------------------


def compute_statistics(dataset: AnnotationDataset,
                       decided: Sequence[AnnotationRecord],
                       queue: Sequence[AmbiguityItem],
                       verdicts: Sequence[AmbiguityVerdict],
                       config: Mapping[str, Any]) -> dict[str, Any]:
    """基于真实标注复算标签分布、置信分位数、熵、歧义率等。"""
    total = len(dataset.annotations)
    confidences = [a.confidence for a in dataset.annotations]
    label_counts: dict[str, int] = {}
    for a in decided:
        label_counts[a.label] = label_counts.get(a.label, 0) + 1
    annotator_counts: dict[str, int] = {}
    for a in dataset.annotations:
        annotator_counts[a.annotator_id] = \
            annotator_counts.get(a.annotator_id, 0) + 1
    reason_counts: dict[str, int] = {}
    for v in verdicts:
        for r in v.reasons:
            reason_counts[r] = reason_counts.get(r, 0) + 1
    z = normal_ppf(0.975)
    ratio_ci = wilson_interval(len(decided), total, z) if total else (0.0, 0.0)
    return {
        "sample_count": len(dataset.samples),
        "annotation_count": total,
        "decided_count": len(decided),
        "ambiguity_count": len(queue),
        "ambiguity_rate": round6(len(queue) / total) if total else 0.0,
        "label_distribution": dict(sorted(label_counts.items())),
        "label_entropy_bits": round6(shannon_entropy(
            list(label_counts.values()))),
        "confidence_min": round6(min(confidences)) if confidences else 0.0,
        "confidence_max": round6(max(confidences)) if confidences else 0.0,
        "confidence_mean": round6(mean(confidences)),
        "confidence_p25": round6(percentile(confidences, 0.25))
        if confidences else 0.0,
        "confidence_median": round6(percentile(confidences, 0.5))
        if confidences else 0.0,
        "confidence_p75": round6(percentile(confidences, 0.75))
        if confidences else 0.0,
        "per_annotator_count": dict(sorted(annotator_counts.items())),
        "ambiguity_reason_distribution": dict(sorted(reason_counts.items())),
        "manual_rule_count": len(dataset.manual.rules),
        "label_enum_size": len(dataset.manual.label_enum),
        "coverage_ratio": round6(total / len(dataset.samples))
        if dataset.samples else 0.0,
        "decided_ratio_wilson_ci": [round6(ratio_ci[0]), round6(ratio_ci[1])],
        "wilson_z": round6(z),
        "config": dict(config),
    }


# ---------------------------------------------------------------------------
# 10. 产物渲染
# ---------------------------------------------------------------------------


def render_main_payload(dataset: AnnotationDataset,
                        decided: Sequence[AnnotationRecord],
                        queue: Sequence[AmbiguityItem],
                        verdicts: Sequence[AmbiguityVerdict],
                        stats: Mapping[str, Any],
                        conservation: Mapping[str, Any],
                        issues: Sequence[SchemaIssue],
                        dangling: Sequence[Mapping[str, str]],
                        fingerprint: str,
                        config: Mapping[str, Any],
                        generated_at: str) -> dict[str, Any]:
    """主产物 049_annotations_v1.json：已决标注与歧义队列为两个独立顶层集合。"""
    verdict_map = {v.annotation_id: v for v in verdicts}
    lifecycle = []
    for a in dataset.annotations:
        lifecycle.append({
            "annotation_id": a.annotation_id,
            "sample_id": a.sample_id,
            "compliance_status": a.compliance_status,
            "terminal_state": a.terminal_state,
            "decision_trace": list(a.decision_trace),
            "verdict": verdict_map[a.annotation_id].to_dict(),
        })
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": generated_at,
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "project_title": dataset.project_title,
        "reference_time": dataset.reference_time,
        "manual_fingerprint": {
            "manual_id": dataset.manual.manual_id,
            "version": dataset.manual.version,
            "sha256": fingerprint,
            "rule_count": len(dataset.manual.rules),
            "label_enum": list(dataset.manual.label_enum),
        },
        "summary": dict(stats),
        "conservation": dict(conservation),
        "decided_annotations": [a.to_dict() for a in decided],
        "ambiguity_queue": [q.to_dict() for q in queue],
        "validation": {
            "schema_issue_count": len(issues),
            "blocking_error_count": sum(
                1 for i in issues if i.severity == "error"),
            "dangling_rule_refs": [dict(x) for x in dangling],
            "manual_version": dataset.manual.version,
            "all_annotations_manual_compliant": all(
                a.compliance_status == "compliant"
                for a in dataset.annotations),
            "lifecycle_closed": all(
                a.terminal_state in TERMINAL_STATES
                for a in dataset.annotations),
        },
        "ambiguity_policy": {
            "reasons": list(AMBIGUITY_REASONS),
            "confidence_threshold": float(config["confidence_threshold"]),
            "multi_rule_threshold": int(config["multi_rule_threshold"]),
            "rule_label_conflict_definition":
                "援引规则的预期标签集合不唯一，或不含标注标签",
            "queue_status": QUEUE_STATUS,
            "adjudication": "留待后续独立标注与金标准裁决，程序不替人裁决",
        },
        "lifecycle": lifecycle,
    }


def render_detail_payload(dataset: AnnotationDataset) -> dict[str, Any]:
    """结构化 JSON，含完整 dataset.to_dict()，供反序列化往返校验。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "dataset": dataset.to_dict(),
    }


def render_annotation_rows(dataset: AnnotationDataset,
                           verdicts: Sequence[AmbiguityVerdict]
                           ) -> list[dict[str, Any]]:
    """逐标注明细行（CSV 与 JSONL 共用）；列表字段用分号连接。"""
    verdict_map = {v.annotation_id: v for v in verdicts}
    rows: list[dict[str, Any]] = []
    for a in dataset.annotations:
        v = verdict_map[a.annotation_id]
        rows.append({
            "annotation_id": a.annotation_id,
            "sample_id": a.sample_id,
            "label": a.label,
            "annotator_id": a.annotator_id,
            "manual_version": a.manual_version,
            "timestamp": a.timestamp,
            "sequence": a.sequence,
            "rule_refs": ";".join(a.rule_refs),
            "evidence_ref": a.evidence_ref,
            "confidence": a.confidence,
            "submitted_status": a.status,
            "compliance_status": a.compliance_status,
            "terminal_state": a.terminal_state,
            "reasons": ";".join(v.reasons),
        })
    return rows


def render_queue_rows(queue: Sequence[AmbiguityItem]) -> list[dict[str, Any]]:
    """歧义队列单独明细行。"""
    rows: list[dict[str, Any]] = []
    for q in queue:
        rows.append({
            "sample_id": q.sample_id,
            "annotation_id": q.annotation_id,
            "label": q.label,
            "annotator_id": q.annotator_id,
            "manual_version": q.manual_version,
            "confidence": q.confidence,
            "rule_refs": ";".join(q.rule_refs),
            "reasons": ";".join(q.reasons),
            "status": q.status,
            "resolution": q.resolution,
            "queued_at": q.queued_at,
        })
    return rows


def render_jsonl_records(dataset: AnnotationDataset,
                         verdicts: Sequence[AmbiguityVerdict]
                         ) -> list[dict[str, Any]]:
    """JSONL 每行一条完整标注对象 + 其歧义判定。"""
    verdict_map = {v.annotation_id: v for v in verdicts}
    records: list[dict[str, Any]] = []
    for a in dataset.annotations:
        record = a.to_dict()
        record["verdict"] = verdict_map[a.annotation_id].to_dict()
        records.append(record)
    return records


def render_verification_payload(dataset: AnnotationDataset,
                                issues: Sequence[SchemaIssue],
                                dangling: Sequence[Mapping[str, str]],
                                verdicts: Sequence[AmbiguityVerdict],
                                fingerprint: str) -> dict[str, Any]:
    """核验记录：合规问题、悬空引用、歧义判定明细、指纹。"""
    return {
        "step": STEP_NUM,
        "manual_fingerprint": fingerprint,
        "manual_version": dataset.manual.version,
        "rule_ids": dataset.manual.rule_ids,
        "label_enum": list(dataset.manual.label_enum),
        "schema_issues": [i.to_dict() for i in issues],
        "dangling_rule_refs": [dict(x) for x in dangling],
        "ambiguity_verdicts": [v.to_dict() for v in verdicts],
        "submission_statuses": sorted(SUBMISSION_STATUSES),
        "ambiguity_reasons": list(AMBIGUITY_REASONS),
        "statement": "规则引用可解析且版本一致不等于标注正确；"
                     "歧义样本仅被隔离，未被程序裁决",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果。"""
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_markdown(dataset: AnnotationDataset,
                    stats: Mapping[str, Any],
                    conservation: Mapping[str, Any],
                    decided: Sequence[AnnotationRecord],
                    queue: Sequence[AmbiguityItem],
                    issues: Sequence[SchemaIssue],
                    fingerprint: str,
                    checks: Sequence[Check],
                    config: Mapping[str, Any]) -> str:
    """Markdown 报告：回写验收标准、数据来源、手册指纹、统计、两张终态表。"""
    lines: list[str] = []
    lines.append(f"# 步骤 049 · {SLUG} · 评估集标注 v1")
    lines.append("")
    lines.append(f"- 验收标准（原文）：{spec_of(STEP_NUM).acceptance}")
    lines.append(f"- 职责（原文）：{spec_of(STEP_NUM).duty}")
    lines.append(f"- 数据来源：{dataset.data_origin}")
    lines.append(f"- 合成材料标记：{dataset.synthetic}")
    lines.append(f"- 说明：{dataset.notice}")
    lines.append(f"- 手册版本：{dataset.manual.version}；"
                 f"手册指纹（SHA-256）：`{fingerprint}`")
    lines.append(f"- 参考时刻：{dataset.reference_time}")
    lines.append("")
    lines.append("## 1. 口径说明")
    lines.append("")
    lines.append("程序只做结构化、按手册合规校验、歧义识别与隔离、统计与渲染；"
                 "不代写标签、不臆造依据、不替人裁决歧义样本。"
                 "格式合法与规则引用可解析均不等于标注正确。")
    lines.append("")

    lines.append("## 2. 标注手册")
    lines.append("")
    lines.append(io.markdown_table(
        ["规则 ID", "预期标签", "适用范围", "描述"],
        [[r.rule_id, r.expected_label, r.scope, r.description]
         for r in dataset.manual.rules],
    ))
    lines.append(f"标签枚举：{', '.join(dataset.manual.label_enum)}")
    lines.append("")

    lines.append("## 3. 标注者名册（身份与独立性）")
    lines.append("")
    lines.append(io.markdown_table(
        ["标注者 ID", "角色", "受训版本", "活跃", "独立性分组"],
        [[a.annotator_id, a.role, a.trained_manual_version,
          a.active, a.independence_group] for a in dataset.annotators],
    ))

    lines.append("## 4. 标注统计与分布")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["样本数", stats["sample_count"]],
         ["标注数", stats["annotation_count"]],
         ["已决标注数", stats["decided_count"]],
         ["歧义队列数", stats["ambiguity_count"]],
         ["歧义率", stats["ambiguity_rate"]],
         ["标签分布", stats["label_distribution"]],
         ["标签熵(bit)", stats["label_entropy_bits"]],
         ["置信最小值", stats["confidence_min"]],
         ["置信 p25", stats["confidence_p25"]],
         ["置信中位数", stats["confidence_median"]],
         ["置信 p75", stats["confidence_p75"]],
         ["置信最大值", stats["confidence_max"]],
         ["每标注者计数", stats["per_annotator_count"]],
         ["歧义原因分布", stats["ambiguity_reason_distribution"]],
         ["已决比例 Wilson 区间", stats["decided_ratio_wilson_ci"]],
         ["逐样本覆盖率", stats["coverage_ratio"]]],
    ))
    lines.append("")

    lines.append("## 5. 已决标注（按手册执行、非歧义）")
    lines.append("")
    lines.append(io.markdown_table(
        ["样本 ID", "标注 ID", "标签", "标注者", "版本", "依据规则",
         "置信", "终态"],
        [[a.sample_id, a.annotation_id, a.label, a.annotator_id,
          a.manual_version, ";".join(a.rule_refs), a.confidence,
          a.terminal_state] for a in decided],
    ))

    lines.append("## 6. 歧义队列（独立、待裁决、不与已决混合）")
    lines.append("")
    lines.append(io.markdown_table(
        ["样本 ID", "标注 ID", "标签", "标注者", "置信", "依据规则",
         "歧义原因", "触发证据", "状态"],
        [[q.sample_id, q.annotation_id, q.label, q.annotator_id,
          q.confidence, ";".join(q.rule_refs), ";".join(q.reasons),
          q.evidence, q.status] for q in queue],
    ))
    lines.append(f"队列状态统一为 `{QUEUE_STATUS}`，`resolution` 留空，"
                 "交由后续独立标注与金标准裁决处理。")
    lines.append("")

    lines.append("## 7. 互斥与并集守恒")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验项", "值"],
        [[k, conservation[k]] for k in
         ("decided_count", "queue_count", "annotation_count",
          "sample_count", "disjoint", "no_duplicate_decided",
          "no_duplicate_queue", "union_equals_samples",
          "union_equals_annotations", "count_conserved", "complete")],
    ))
    lines.append("")

    lines.append("## 8. 合规校验问题")
    lines.append("")
    if issues:
        lines.append(io.markdown_table(
            ["级别", "路径", "说明"],
            [[i.severity, i.path, i.message] for i in issues],
        ))
    else:
        lines.append("无合规校验问题（全部标注按手册执行、悬空引用为零）。")
        lines.append("")

    lines.append("## 9. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    ))

    lines.append("## 10. 歧义判定口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["原因", "触发条件"],
        [["low_confidence", f"置信度 < {config['confidence_threshold']}"],
         ["multi_rule_hit", f"援引规则数 >= {config['multi_rule_threshold']}"],
         ["rule_label_conflict", "援引规则的预期标签不唯一，或不含标注标签"],
         ["annotator_flag", "标注者主动标记需裁决"]],
    ))
    lines.append(f"验收原文回写：{spec_of(STEP_NUM).acceptance}")
    lines.append(f"数据来源标记：{dataset.data_origin}")
    lines.append("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 11. 内嵌自测（确定性、不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)) \
            and not isinstance(actual, bool) \
            and not isinstance(expected, bool):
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


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。

    所有构造数据都定义在本函数内部的局部作用域，属于合法的自检材料，
    绝不写进正文逻辑当作结果。
    """
    cases: list[dict[str, Any]] = []

    def payload() -> dict[str, Any]:
        return {
            "project_title": "自检标注材料",
            "reference_time": "2026-02-01T00:00:00Z",
            "synthetic": True,
            "notice": SELFTEST_NOTICE,
            "manual": {
                "manual_id": "SELF-MANUAL",
                "version": "1.0.0",
                "effective_from": "2026-01-01T00:00:00Z",
                "label_enum": ["entailment", "contradiction", "neutral"],
                "rules": [
                    {"rule_id": "R1", "description": "直接支持",
                     "expected_label": "entailment", "scope": "direct"},
                    {"rule_id": "R2", "description": "复述支持",
                     "expected_label": "entailment", "scope": "paraphrase"},
                    {"rule_id": "R3", "description": "明确否定",
                     "expected_label": "contradiction", "scope": "negation"},
                    {"rule_id": "R4", "description": "证据不足",
                     "expected_label": "neutral", "scope": "weak"},
                ],
            },
            "annotators": [
                {"annotator_id": "A1", "display_name": "甲", "role": "primary",
                 "trained_manual_version": "1.0.0", "active": True,
                 "independence_group": "G1"},
                {"annotator_id": "A2", "display_name": "乙", "role": "primary",
                 "trained_manual_version": "1.0.0", "active": True,
                 "independence_group": "G2"},
            ],
            "samples": [
                {"sample_id": "S1", "content": "样本一", "source_ref": "src/1"},
                {"sample_id": "S2", "content": "样本二", "source_ref": "src/2"},
                {"sample_id": "S3", "content": "样本三", "source_ref": "src/3"},
                {"sample_id": "S4", "content": "样本四", "source_ref": "src/4",
                 "exclude_annotators": ["A2"]},
                {"sample_id": "S5", "content": "样本五", "source_ref": "src/5"},
                {"sample_id": "S6", "content": "样本六", "source_ref": "src/6"},
            ],
            "annotations": [
                {"annotation_id": "AN1", "sample_id": "S1",
                 "label": "entailment", "annotator_id": "A1",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:00:00Z",
                 "sequence": 1, "rule_refs": ["R1"], "evidence_ref": "S1::1-9",
                 "confidence": 0.95, "status": "submitted"},
                {"annotation_id": "AN2", "sample_id": "S2",
                 "label": "entailment", "annotator_id": "A2",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:10:00Z",
                 "sequence": 2, "rule_refs": ["R2"], "evidence_ref": "S2::1-9",
                 "confidence": 0.90, "status": "submitted"},
                {"annotation_id": "AN3", "sample_id": "S3",
                 "label": "contradiction", "annotator_id": "A1",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:20:00Z",
                 "sequence": 3, "rule_refs": ["R3"], "evidence_ref": "S3::1-9",
                 "confidence": 0.93, "status": "submitted"},
                {"annotation_id": "AN4", "sample_id": "S4",
                 "label": "neutral", "annotator_id": "A1",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:30:00Z",
                 "sequence": 4, "rule_refs": ["R4"], "evidence_ref": "S4::1-9",
                 "confidence": 0.88, "status": "submitted"},
                {"annotation_id": "AN5", "sample_id": "S5",
                 "label": "neutral", "annotator_id": "A2",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:40:00Z",
                 "sequence": 5, "rule_refs": ["R4"], "evidence_ref": "S5::1-9",
                 "confidence": 0.40, "status": "submitted"},
                {"annotation_id": "AN6", "sample_id": "S6",
                 "label": "entailment", "annotator_id": "A2",
                 "manual_version": "1.0.0", "timestamp": "2026-01-05T09:50:00Z",
                 "sequence": 6, "rule_refs": ["R1", "R3"],
                 "evidence_ref": "S6::1-9", "confidence": 0.87,
                 "status": "flagged", "ambiguity_flag": True},
            ],
            "config_override": {},
        }

    def mk() -> AnnotationDataset:
        return dataset_from_payload(payload(), DEFAULT_CONFIG,
                                    data_origin="SYNTHETIC_SELFTEST")

    def mutate(fn: Callable[[dict[str, Any]], None]) -> AnnotationDataset:
        p = payload()
        fn(p)
        return dataset_from_payload(p, DEFAULT_CONFIG,
                                    data_origin="SYNTHETIC_SELFTEST")

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("spec_acceptance_text",
                       "歧义样本单独队列" in spec_of(STEP_NUM).acceptance,
                       True))
    cases.append(_case("required_main_keys_count", len(REQUIRED_MAIN_KEYS), 17))

    # --- 文本工具 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a\t b\n c  "), "a b c"))
    cases.append(_case("normalize_id", normalize_id("  AB - 1  "), "AB - 1"))
    cases.append(_case("fold_case", fold_case("Straße"), "strasse"))
    cases.append(_case("tokenize", tokenize("A, b-c!"), ["a", "b", "c"]))
    cases.append(_case("slugify", slugify("Hello, World! 2025"),
                       "hello-world-2025"))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_levenshtein_sim",
                       normalized_levenshtein_sim("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("jaccard_overlap",
                       jaccard(["a", "b"], ["b", "c"]), 1.0 / 3.0,
                       tolerance=1e-12))
    cases.append(_case("jaccard_empty", jaccard([], []), 1.0))
    cases.append(_case("token_jaccard",
                       token_jaccard("a b", "b c"), 1.0 / 3.0,
                       tolerance=1e-12))

    # --- 数值内核（已知参考值）---
    cases.append(_case("erf_zero", erf(0.0), 0.0, tolerance=1e-12))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-12))
    cases.append(_case("normal_cdf_1_96", normal_cdf(1.96),
                       0.9750021, tolerance=1e-5))
    cases.append(_case("normal_cdf_neg_1_96", normal_cdf(-1.96),
                       0.0249979, tolerance=1e-5))
    cases.append(_case("normal_ppf_half", normal_ppf(0.5),
                       0.0, tolerance=1e-4))
    cases.append(_case("normal_ppf_975", normal_ppf(0.975),
                       1.959964, tolerance=1e-3))
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_quarter",
                       percentile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case("percentile_single",
                       percentile([5.0], 0.5), 5.0))
    cases.append(_case("percentile_clamp_high",
                       percentile([1, 2, 3, 4], 2.0), 4.0))
    cases.append(_case("percentile_clamp_low",
                       percentile([1, 2, 3, 4], -1.0), 1.0))
    cases.append(_case("shannon_entropy_balanced",
                       shannon_entropy([2, 2]), 1.0))
    cases.append(_case("shannon_entropy_pure",
                       shannon_entropy([4, 0, 0, 0]), 0.0))
    cases.append(_case("shannon_entropy_4way",
                       shannon_entropy([1, 1, 1, 1]), 2.0))
    cases.append(_case("wilson_lo",
                       wilson_interval(5, 10, 1.96)[0], 0.2366,
                       tolerance=0.001))
    cases.append(_case("wilson_hi",
                       wilson_interval(5, 10, 1.96)[1], 0.7634,
                       tolerance=0.001))
    cases.append(_case("wilson_empty_n", wilson_interval(0, 0, 1.96),
                       (0.0, 0.0)))
    cases.append(_case("mean_values", mean([1, 2, 3, 4]), 2.5))
    cases.append(_case("mean_empty", mean([]), 0.0))
    cases.append(_case("clamp_high", clamp(1.5, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_low", clamp(-0.5, 0.0, 1.0), 0.0))

    # --- 时间与指纹 ---
    cases.append(_case("parse_timestamp_z",
                       parse_timestamp("2026-01-05T09:00:00Z").isoformat(),
                       "2026-01-05T09:00:00+00:00"))
    cases.append(_case("parse_timestamp_offset_hour",
                       parse_timestamp("2026-01-05T17:00:00+08:00").hour, 9))
    cases.append(_case("parse_timestamp_no_tz_raises",
                       _expect_raises(
                           lambda: parse_timestamp("2026-01-05T09:00:00"),
                           TimestampError), True))
    cases.append(_case("parse_timestamp_bad_raises",
                       _expect_raises(
                           lambda: parse_timestamp("not-a-time"),
                           TimestampError), True))
    cases.append(_case("utc_declared_z",
                       timestamp_declares_utc("2026-01-05T09:00:00Z"), True))
    cases.append(_case("utc_declared_offset",
                       timestamp_declares_utc("2026-01-05T17:00:00+08:00"),
                       False))
    cases.append(_case("timestamp_not_after",
                       timestamp_not_after("2026-01-05T09:00:00Z",
                                           "2026-01-10T00:00:00Z"), True))
    cases.append(_case("timestamps_non_decreasing",
                       timestamps_non_decreasing(
                           ["2026-01-05T09:00:00Z",
                            "2026-01-05T09:10:00Z"]), True))
    cases.append(_case("sequence_strict_increasing",
                       sequence_strictly_increasing([1, 2, 3]), True))
    cases.append(_case("sequence_not_strict",
                       sequence_strictly_increasing([1, 1, 3]), False))
    m = mk().manual
    fp1 = manual_fingerprint(m)
    cases.append(_case("fingerprint_stable", manual_fingerprint(m), fp1))
    cases.append(_case("fingerprint_length", len(fp1), 64))
    m_changed = AnnotationManual.from_dict(m.to_dict())
    m_changed.rules[0].description = "改动的描述"
    cases.append(_case("fingerprint_content_sensitive",
                       manual_fingerprint(m_changed) != fp1, True))
    cases.append(_case("rule_id_set_size", len(rule_id_set(m)), 4))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_manual_rule",
                       ManualRule.from_dict(m.rules[0].to_dict()).to_dict(),
                       m.rules[0].to_dict()))
    cases.append(_case("roundtrip_manual",
                       AnnotationManual.from_dict(m.to_dict()).to_dict(),
                       m.to_dict()))
    cases.append(_case("roundtrip_annotator",
                       Annotator.from_dict(mk().annotators[0].to_dict()).to_dict(),
                       mk().annotators[0].to_dict()))
    cases.append(_case("roundtrip_sample",
                       EvalSample.from_dict(mk().samples[3].to_dict()).to_dict(),
                       mk().samples[3].to_dict()))
    cases.append(_case("roundtrip_annotation",
                       AnnotationRecord.from_dict(
                           mk().annotations[0].to_dict()).to_dict(),
                       mk().annotations[0].to_dict()))
    v = AmbiguityVerdict(sample_id="S1", annotation_id="AN1",
                         is_ambiguous=True, reasons=["low_confidence"],
                         evidence={"confidence": 0.4})
    cases.append(_case("roundtrip_verdict",
                       AmbiguityVerdict.from_dict(v.to_dict()).to_dict(),
                       v.to_dict()))
    qi = AmbiguityItem(sample_id="S1", annotation_id="AN1", label="neutral",
                       annotator_id="A1", manual_version="1.0.0",
                       confidence=0.4, rule_refs=["R4"],
                       reasons=["low_confidence"], evidence={"x": 1},
                       queued_at="2026-02-01T00:00:00Z")
    cases.append(_case("roundtrip_ambiguity_item",
                       AmbiguityItem.from_dict(qi.to_dict()).to_dict(),
                       qi.to_dict()))
    ds = mk()
    cases.append(_case("roundtrip_dataset",
                       AnnotationDataset.from_dict(ds.to_dict()).to_dict(),
                       ds.to_dict()))
    si = SchemaIssue("a.b", "说明", "error")
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(si.to_dict()).to_dict(),
                       si.to_dict()))

    # --- 按手册执行 / 身份 / 标签 / 覆盖度校验 ---
    cases.append(_case("build_manual_rule_count", len(m.rules), 4))
    cases.append(_case("build_manual_label_enum",
                       list(m.label_enum),
                       ["entailment", "contradiction", "neutral"]))
    cases.append(_case("validate_manual_ok",
                       len(validate_manual(m)), 0))
    cases.append(_case("validate_dataset_ok",
                       len([i for i in validate_dataset(mk(), DEFAULT_CONFIG)
                            if i.severity == "error"]), 0))
    cases.append(_case("dangling_rule_ref_detected",
                       any("悬空" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0][
                               "rule_refs"].append("R_MISSING")),
                           DEFAULT_CONFIG)), True))
    cases.append(_case("empty_rule_refs_detected",
                       any("未声明" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0].update(
                               {"rule_refs": []})), DEFAULT_CONFIG)), True))
    cases.append(_case("manual_version_mismatch_detected",
                       any("版本" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0].update(
                               {"manual_version": "0.9.0"})),
                           DEFAULT_CONFIG)), True))
    cases.append(_case("illegal_label_detected",
                       any("标签" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0].update(
                               {"label": "unknown"})), DEFAULT_CONFIG)), True))
    cases.append(_case("unregistered_annotator_detected",
                       any("注册" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0].update(
                               {"annotator_id": "A_X"})), DEFAULT_CONFIG)),
                       True))
    cases.append(_case("excluded_annotator_detected",
                       any("回避" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][3].update(
                               {"annotator_id": "A2"})), DEFAULT_CONFIG)), True))
    cases.append(_case("confidence_out_of_range_detected",
                       any("置信" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][0].update(
                               {"confidence": 1.4})), DEFAULT_CONFIG)), True))
    cases.append(_case("duplicate_sample_detected",
                       any("重复标注" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"][1].update(
                               {"sample_id": "S1"})), DEFAULT_CONFIG)), True))
    cases.append(_case("missing_sample_detected",
                       any("缺少标注" in i.message for i in validate_dataset(
                           mutate(lambda p: p["annotations"].pop()),
                           DEFAULT_CONFIG)), True))
    cases.append(_case("collect_dangling_empty",
                       len(collect_dangling_rule_refs(mk())), 0))

    # --- 歧义判定 / 分类 / 守恒 ---
    ds2 = mk()
    cfg = ds2.config
    rmap = {r.rule_id: r for r in ds2.manual.rules}
    v_low = detect_ambiguity(ds2.annotations[4], rule_map=rmap, config=cfg)
    cases.append(_case("detect_low_confidence", v_low.reasons,
                       ["low_confidence"]))
    v_multi = detect_ambiguity(ds2.annotations[5], rule_map=rmap, config=cfg)
    cases.append(_case("detect_multi_rule_and_conflict",
                       "multi_rule_hit" in v_multi.reasons
                       and "rule_label_conflict" in v_multi.reasons
                       and "annotator_flag" in v_multi.reasons, True))
    v_ok = detect_ambiguity(ds2.annotations[0], rule_map=rmap, config=cfg)
    cases.append(_case("detect_normal_not_ambiguous",
                       v_ok.is_ambiguous, False))
    cases.append(_case("verdict_reasons_in_enum",
                       all(r in AMBIGUITY_REASONS for r in v_multi.reasons),
                       True))
    cases.append(_case("verdict_evidence_nonempty",
                       bool(v_multi.evidence), True))
    dec, que, ver = classify_annotations(
        ds2, cfg, generated_at="2026-02-01T00:00:00Z",
        fingerprint=manual_fingerprint(ds2.manual))
    cases.append(_case("classify_decided_count", len(dec), 4))
    cases.append(_case("classify_queue_count", len(que), 2))
    cases.append(_case("classify_verdict_count", len(ver), 6))
    cases.append(_case("classify_queue_status",
                       all(q.status == QUEUE_STATUS for q in que), True))
    cases.append(_case("classify_queue_resolution_empty",
                       all(q.resolution == "" for q in que), True))
    cons = conservation_check(ds2, dec, que)
    cases.append(_case("conservation_disjoint", cons["disjoint"], True))
    cases.append(_case("conservation_union_samples",
                       cons["union_equals_samples"], True))
    cases.append(_case("conservation_count",
                       cons["count_conserved"], True))
    cases.append(_case("conservation_complete", cons["complete"], True))
    cases.append(_case("terminal_states_closed",
                       all(a.terminal_state in TERMINAL_STATES
                           for a in ds2.annotations), True))
    cases.append(_case("decision_trace_length",
                       all(len(a.decision_trace) == 3
                           for a in ds2.annotations), True))

    # --- 统计 ---
    stats = compute_statistics(ds2, dec, que, ver, cfg)
    cases.append(_case("stats_annotation_count",
                       stats["annotation_count"], 6))
    cases.append(_case("stats_ambiguity_rate",
                       stats["ambiguity_rate"], round6(2 / 6)))
    cases.append(_case("stats_label_distribution",
                       stats["label_distribution"],
                       {"contradiction": 1, "entailment": 2, "neutral": 1}))
    cases.append(_case("stats_confidence_median_recompute",
                       stats["confidence_median"],
                       round6(percentile([a.confidence
                                          for a in ds2.annotations], 0.5))))
    cases.append(_case("stats_label_entropy_recompute",
                       stats["label_entropy_bits"],
                       round6(shannon_entropy([2, 1, 1]))))
    cases.append(_case("stats_reason_distribution",
                       stats["ambiguity_reason_distribution"].get(
                           "multi_rule_hit", 0), 1))
    cases.append(_case("stats_coverage_ratio",
                       stats["coverage_ratio"], 1.0))
    cases.append(_case("stats_wilson_ci_pair",
                       len(stats["decided_ratio_wilson_ci"]), 2))

    # --- 渲染 ---
    fp = manual_fingerprint(ds2.manual)
    main = render_main_payload(
        ds2, dec, que, ver, stats, cons, [], [], fp, cfg,
        "2026-02-01T00:00:00Z")
    cases.append(_case("render_main_keys_complete",
                       all(k in main for k in REQUIRED_MAIN_KEYS), True))
    cases.append(_case("render_main_queue_separate_key",
                       "ambiguity_queue" in main
                       and "decided_annotations" in main, True))
    cases.append(_case("render_main_dangling_zero",
                       len(main["validation"]["dangling_rule_refs"]), 0))
    rows = render_annotation_rows(ds2, ver)
    cases.append(_case("render_csv_rows_count", len(rows), 6))
    cases.append(_case("render_csv_fields",
                       tuple(rows[0].keys()), ANNOTATION_CSV_FIELDS))
    qrows = render_queue_rows(que)
    cases.append(_case("render_queue_rows_count", len(qrows), 2))
    jl = render_jsonl_records(ds2, ver)
    cases.append(_case("render_jsonl_records_count", len(jl), 6))
    cases.append(_case("render_jsonl_has_verdict",
                       "verdict" in jl[0], True))
    report = render_markdown(ds2, stats, cons, dec, que, [], fp, [], cfg)
    cases.append(_case("render_markdown_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("render_markdown_data_origin",
                       ds2.data_origin in report, True))
    cases.append(_case("render_markdown_queue_section",
                       "歧义队列" in report, True))
    ver_payload = render_verification_payload(ds2, [], [], ver, fp)
    cases.append(_case("render_verification_keys",
                       all(k in ver_payload for k in
                           ("manual_fingerprint", "schema_issues",
                            "dangling_rule_refs", "ambiguity_verdicts")), True))
    st_payload = render_self_test_payload([
        {"name": "a", "passed": True}, {"name": "b", "passed": False}])
    cases.append(_case("render_selftest_payload_passed",
                       st_payload["passed"], 1))
    detail = render_detail_payload(ds2)
    cases.append(_case("detail_roundtrip",
                       AnnotationDataset.from_dict(
                           detail["dataset"]).to_dict(),
                       detail["dataset"]))

    # --- 异常路径 ---
    cases.append(_case("normal_ppf_bad_raises",
                       _expect_raises(lambda: normal_ppf(1.5), ValueError),
                       True))
    cases.append(_case("percentile_empty_raises",
                       _expect_raises(lambda: percentile([], 0.5), ValueError),
                       True))
    cases.append(_case("build_manual_bad_raises",
                       _expect_raises(lambda: build_manual({}),
                                      ManualSchemaError), True))
    cases.append(_case("merge_config_override",
                       merge_config(DEFAULT_CONFIG,
                                    {"confidence_threshold": 0.8})[
                           "confidence_threshold"], 0.8))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤类
# ---------------------------------------------------------------------------


class Step049(Step):
    """049 eval_set_annotation：评估集标注记录、按手册校验、歧义单独队列。"""

    SPEC_NUM = 49  # 与 steps_data.py 的 num=49 对应（审计按字面量校验）
    requires_human = True
    description = ("结构化评估集标注记录，逐条校验按手册执行，把歧义样本分流到"
                   "独立队列并做互斥/守恒/覆盖度/统计核验")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: AnnotationDataset | None = None
        self.issues: list[SchemaIssue] = []
        self.decided: list[AnnotationRecord] = []
        self.queue: list[AmbiguityItem] = []
        self.verdicts: list[AmbiguityVerdict] = []
        self.stats: dict[str, Any] = {}
        self.conservation: dict[str, Any] = {}
        self.fingerprint = ""
        self.generated_at = ""
        self.dangling: list[dict[str, str]] = []
        self.selftest_results: list[dict[str, Any]] = []
        self.upstream_048_available = False

    def _load(self) -> None:
        self.dataset = load_annotation_dataset(self.ctx, self.config)
        # 输入级 config_override 已在 dataset_from_payload 中合并。
        self.config = dict(self.dataset.config)
        # 048（评估集原始样本）为可选上游：仅登记可用性，不复制其内容，
        # 不伪造上游产物；缺失不作失败，但如实记录。
        upstream_view = self.ctx.upstream(48, optional=True)
        self.upstream_048_available = upstream_view is not None

    def _validate(self) -> None:
        assert self.dataset is not None
        self.issues = validate_dataset(self.dataset, self.config)
        blocking = [i for i in self.issues if i.severity == "error"]
        if blocking:
            raise AnnotationSchemaError(
                "输入材料不满足 049 验收标准，停止产出：\n  - "
                + "\n  - ".join(str(e) for e in blocking[:12]))
        self.dangling = collect_dangling_rule_refs(self.dataset)

    def _analyze(self) -> None:
        assert self.dataset is not None
        self.generated_at = io.utc_now_iso()
        self.fingerprint = manual_fingerprint(self.dataset.manual)
        self.decided, self.queue, self.verdicts = classify_annotations(
            self.dataset, self.config, generated_at=self.generated_at,
            fingerprint=self.fingerprint)
        self.conservation = conservation_check(
            self.dataset, self.decided, self.queue)
        self.stats = compute_statistics(
            self.dataset, self.decided, self.queue, self.verdicts, self.config)
        if not self.conservation["complete"]:
            raise AnnotationSchemaError(
                "歧义队列与已决标注未满足互斥/并集守恒/覆盖度："
                + io.dumps_json(self.conservation, pretty=False))

    def _write(self) -> list[Any]:
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        dataset = self.dataset
        written: list[Any] = []

        main = render_main_payload(
            dataset, self.decided, self.queue, self.verdicts, self.stats,
            self.conservation, self.issues, self.dangling, self.fingerprint,
            self.config, self.generated_at)
        written.append(store.write_json(ARTIFACT_MAIN, main))
        written.append(store.write_json(
            ARTIFACT_DETAIL, render_detail_payload(dataset)))

        rows = render_annotation_rows(dataset, self.verdicts)
        written.append(store.write_csv(
            ARTIFACT_CSV, rows, fieldnames=list(ANNOTATION_CSV_FIELDS)))
        written.append(store.write_jsonl(
            ARTIFACT_JSONL, render_jsonl_records(dataset, self.verdicts)))
        written.append(store.write_csv(
            ARTIFACT_QUEUE_CSV, render_queue_rows(self.queue),
            fieldnames=list(QUEUE_CSV_FIELDS)))

        written.append(store.write_json(ARTIFACT_STATISTICS, {
            "step": STEP_NUM,
            "summary": self.stats,
            "conservation": self.conservation,
            "manual_fingerprint": self.fingerprint,
            "formula_notes": {
                "label_entropy_bits": "-sum(p*log2(p)) over decided labels",
                "confidence_median": "linear-interpolated percentile p=0.5",
                "decided_ratio_wilson_ci":
                    "Wilson score interval with z=normal_ppf(0.975)",
            },
        }))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(
                dataset, self.issues, self.dangling, self.verdicts,
                self.fingerprint)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态
        # 与最终实际状态一致。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dataset, self.stats, self.conservation, self.decided, self.queue,
            self.issues, self.fingerprint, preview_checks, self.config)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dataset, self.stats, self.conservation, self.decided, self.queue,
            self.issues, self.fingerprint, final_checks, self.config)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._validate()
        self._analyze()
        written = self._write()
        assert self.dataset is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "sample_count": len(self.dataset.samples),
                "annotation_count": len(self.dataset.annotations),
                "decided_count": len(self.decided),
                "ambiguity_queue_count": len(self.queue),
                "ambiguity_rate": self.stats["ambiguity_rate"],
                "manual_version": self.dataset.manual.version,
                "manual_fingerprint": self.fingerprint,
                "dangling_rule_ref_count": len(self.dangling),
                "conservation_complete": self.conservation["complete"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "schema_error_count": sum(1 for i in self.issues
                                          if i.severity == "error"),
                "upstream_048_available": self.upstream_048_available,
                "data_origin": self.dataset.data_origin,
            },
            note="标注标签、依据规则、置信均来自输入材料；程序只做按手册合规"
                 "校验、歧义识别与隔离、统计与渲染，不代写标签、不替人裁决",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 049 验收标准逐条转成基于产物内容/真实复算的断言。"""
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        try:
            main = self.store.read_json(ARTIFACT_MAIN)
        except (FileNotFoundError, OSError, ValueError):
            main = {}
        try:
            detail = self.store.read_json(ARTIFACT_DETAIL)
        except (FileNotFoundError, OSError, ValueError):
            detail = {}
        manual = dataset.manual
        known = rule_id_set(manual)
        annotations = dataset.annotations
        labels = set(manual.label_enum)
        annotator_map = _annotator_map(dataset)
        sample_map = _sample_map(dataset)

        # 1. 主产物 schema 完整
        checks.append(Check(
            "main_artifact_schema_complete",
            all(k in main for k in REQUIRED_MAIN_KEYS),
            f"主产物顶层键 {len(main)} 个，必备 {len(REQUIRED_MAIN_KEYS)} 个",
            ARTIFACT_MAIN))
        # 2. 手册版本指纹可复算
        checks.append(Check(
            "manual_fingerprint_recomputable",
            main.get("manual_fingerprint", {}).get("sha256", "")
            == manual_fingerprint(manual),
            "主产物手册指纹等于对规范化手册真实计算的 SHA-256",
            ARTIFACT_MAIN))
        # 3. 每条标注绑定存在的手册规则（按手册执行，悬空即不合格）
        checks.append(Check(
            "every_annotation_binds_existing_rule",
            bool(annotations) and all(
                a.rule_refs and all(r in known for r in a.rule_refs)
                for a in annotations),
            f"{sum(1 for a in annotations if a.rule_refs and all(r in known for r in a.rule_refs))}"
            f"/{len(annotations)} 条标注的依据规则均存在于手册",
            ARTIFACT_MAIN))
        # 4. 悬空规则引用记录为零
        dangling_recorded = main.get("validation", {}).get(
            "dangling_rule_refs", ["missing"])
        checks.append(Check(
            "no_dangling_rule_refs_recorded",
            dangling_recorded == [],
            f"核验记录中的悬空引用 {len(dangling_recorded)} 条",
            ARTIFACT_VERIFICATION))
        # 5. 手册版本一致
        checks.append(Check(
            "manual_version_consistent",
            bool(annotations) and all(
                a.manual_version == manual.version for a in annotations),
            f"全部标注所用版本与手册 {manual.version} 一致",
            ARTIFACT_MAIN))
        # 6. 标签枚举合法
        checks.append(Check(
            "label_enum_legal",
            bool(annotations) and all(a.label in labels for a in annotations),
            "全部标签在手册标签枚举内", ARTIFACT_MAIN))
        # 7. 标注者身份注册且活跃
        checks.append(Check(
            "annotator_registered_and_active",
            bool(annotations) and all(
                a.annotator_id in annotator_map
                and annotator_map[a.annotator_id].active for a in annotations),
            "全部标注者已注册且处于活跃状态", ARTIFACT_MAIN))
        # 8. 标注者受训版本匹配
        checks.append(Check(
            "annotator_trained_version_matches",
            bool(annotations) and all(
                a.annotator_id in annotator_map
                and annotator_map[a.annotator_id].trained_manual_version
                == manual.version for a in annotations),
            "全部标注者受训手册版本与当前手册一致", ARTIFACT_MAIN))
        # 9. 标注者独立性：回避约束
        checks.append(Check(
            "annotator_independence_no_excluded",
            bool(annotations) and all(
                a.annotator_id not in
                sample_map[a.sample_id].exclude_annotators
                for a in annotations if a.sample_id in sample_map),
            "无标注者命中其标注样本的回避约束", ARTIFACT_MAIN))
        # 10. 逐样本单标注者 + 覆盖度
        sample_refs = [a.sample_id for a in annotations]
        all_sample_ids = [s.sample_id for s in dataset.samples]
        checks.append(Check(
            "per_sample_exactly_one_annotation",
            bool(sample_refs) and len(sample_refs) == len(set(sample_refs))
            and set(sample_refs) == set(all_sample_ids),
            f"标注样本 {len(set(sample_refs))}/{len(all_sample_ids)} 覆盖且无重复",
            ARTIFACT_MAIN))
        # 11. 时间戳与录入顺序
        sequences = [a.sequence for a in annotations]
        timestamps = [a.timestamp for a in annotations]
        try:
            time_ok = (timestamps_non_decreasing(timestamps)
                       and sequence_strictly_increasing(sequences)
                       and all(timestamp_declares_utc(t) for t in timestamps)
                       and all(parse_timestamp(t) for t in timestamps))
        except TimestampError:
            time_ok = False
        checks.append(Check(
            "timestamps_utc_valid_and_ordered",
            bool(annotations) and time_ok,
            "时间戳可解析、明确 UTC、录入序号递增且时间非递减",
            ARTIFACT_MAIN))
        # 12. 已决标注全部按手册合规
        decided_payload = main.get("decided_annotations", [])
        checks.append(Check(
            "decided_all_manual_compliant",
            bool(decided_payload) and all(
                row.get("compliance_status") == "compliant"
                and row.get("rule_refs")
                and all(r in known for r in row.get("rule_refs", []))
                for row in decided_payload),
            f"已决标注 {len(decided_payload)} 条全部按手册执行",
            ARTIFACT_MAIN))
        # 13. 歧义队列独立存在且状态为待裁决
        queue_payload = main.get("ambiguity_queue", [])
        checks.append(Check(
            "ambiguity_queue_separate_and_pending",
            "ambiguity_queue" in main
            and all(q.get("status") == QUEUE_STATUS
                    and q.get("resolution", "x") == "" for q in queue_payload),
            f"独立队列 {len(queue_payload)} 项，状态均为 {QUEUE_STATUS}",
            ARTIFACT_MAIN))
        # 14. 歧义原因可解释且在枚举内、附证据
        checks.append(Check(
            "ambiguity_reasons_explainable",
            bool(queue_payload) and all(
                q.get("reasons")
                and all(r in AMBIGUITY_REASONS for r in q["reasons"])
                and q.get("evidence") for q in queue_payload),
            "每条队列项均带枚举内原因与非空触发证据", ARTIFACT_MAIN))
        # 15. 队列与已决互斥
        decided_ids = [row.get("sample_id") for row in decided_payload]
        queue_ids = [q.get("sample_id") for q in queue_payload]
        checks.append(Check(
            "queue_decided_disjoint",
            set(decided_ids).isdisjoint(set(queue_ids)),
            f"已决 {len(decided_ids)} 与队列 {len(queue_ids)} 样本 ID 不相交",
            ARTIFACT_MAIN))
        # 16. 并集守恒覆盖全部样本
        checks.append(Check(
            "union_conservation_covers_all_samples",
            set(decided_ids) | set(queue_ids) == set(all_sample_ids)
            and len(decided_ids) + len(queue_ids)
            == len(annotations) == len(all_sample_ids),
            f"已决+队列 = {len(decided_ids)}+{len(queue_ids)} "
            f"= 样本 {len(all_sample_ids)}", ARTIFACT_MAIN))
        # 17. 统计标签分布可从已决标注复算
        recomputed_labels: dict[str, int] = {}
        for row in decided_payload:
            recomputed_labels[row["label"]] = \
                recomputed_labels.get(row["label"], 0) + 1
        checks.append(Check(
            "statistics_label_distribution_recomputable",
            main.get("summary", {}).get("label_distribution")
            == dict(sorted(recomputed_labels.items())),
            "主产物标签分布等于从已决标注真实复算", ARTIFACT_STATISTICS))
        # 18. 置信中位数可复算
        reconf = [a.confidence for a in annotations]
        checks.append(Check(
            "statistics_confidence_median_recomputable",
            reconf and main.get("summary", {}).get("confidence_median")
            == round6(percentile(reconf, 0.5)),
            "主产物置信中位数等于真实分位数复算", ARTIFACT_STATISTICS))
        # 19. 守恒记录 self-consistency
        checks.append(Check(
            "conservation_record_complete",
            bool(main.get("conservation", {}).get("complete", False))
            and bool(self.conservation.get("complete", False)),
            "主产物与运行时守恒校验均为 complete", ARTIFACT_MAIN))
        # 20. CSV 行数
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "csv_row_count_matches",
            len(csv_rows) == len(annotations),
            f"CSV 行数 {len(csv_rows)} 应等于标注数 {len(annotations)}",
            ARTIFACT_CSV))
        # 21. JSONL 行数
        try:
            jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_JSONL))
        except (FileNotFoundError, OSError, ValueError):
            jsonl_rows = []
        checks.append(Check(
            "jsonl_row_count_matches",
            len(jsonl_rows) == len(annotations),
            f"JSONL 行数 {len(jsonl_rows)} 应等于标注数 {len(annotations)}",
            ARTIFACT_JSONL))
        # 22. 歧义队列 CSV 只含队列项
        try:
            qcsv = io.read_csv(self.store.resolve(ARTIFACT_QUEUE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            qcsv = []
        checks.append(Check(
            "queue_csv_only_ambiguous_samples",
            len(qcsv) == len(queue_payload)
            and all(row.get("sample_id") in set(queue_ids) for row in qcsv),
            f"队列 CSV {len(qcsv)} 行，样本均属于独立队列",
            ARTIFACT_QUEUE_CSV))
        # 23. 结构化 JSON 往返
        try:
            rebuilt = AnnotationDataset.from_dict(detail["dataset"])
            roundtrip_ok = rebuilt.to_dict() == detail["dataset"]
        except (KeyError, TypeError, ValueError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_DETAIL))
        # 24. 闭环状态机：每条标注有终态与三段轨迹
        checks.append(Check(
            "lifecycle_closed_for_every_annotation",
            bool(annotations) and all(
                a.terminal_state in TERMINAL_STATES
                and a.compliance_status in COMPLIANCE_STATES
                and len(a.decision_trace) == 3 for a in annotations),
            "每条标注均有合规状态、终态与完整闭环轨迹", ARTIFACT_MAIN))
        # 25. Markdown 回写验收标准与数据来源
        checks.append(Check(
            "markdown_states_acceptance_and_origin",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text
            and dataset.data_origin in report_text,
            "Markdown 报告回写原始验收标准并声明数据来源", ARTIFACT_MD))
        # 26. 内嵌自测全部通过
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step049


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 049 eval_set_annotation：评估集标注、按手册校验、"
                    "歧义样本单独队列")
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
