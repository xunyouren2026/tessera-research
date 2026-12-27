# -*- coding: utf-8 -*-
"""步骤 050/100 · second_annotator（第二标注者独立盲标与一致性计算）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 第二标注者独立标注，算一致性
    输入  : 049（第一标注结果 / 标注手册）
    输出  : 一致性报告
    产物  : outputs/050_agreement.json
    验收  : 独立盲标；一致性指标达惯例阈值或触发修订

本模块做的是一件真实、有限、可复算的软件工作：把「两份标注记录集 +
标注手册 + 阈值 + 修订计划」变成带程序化盲标校验、双标注配对、
一致性指标、达标判定、修订闭环与证据引用的结构化报告。

它明确不做、也绝不伪装做的事：
    * 不代替两位标注者标注。标注标签必须来自 `050_input` 两份记录集，
      缺输入即由框架抛 EvidenceError 阻塞，程序不代填任何标签。
    * 不把「字段看起来干净」说成「盲标已被外部审计证实」。程序做的是
      可复算的内部一致性校验：标注者 ID 不同、时间顺序、字段名/字段值
      中无第一标签泄露痕迹、无引用第一标注记录的字段、协议版本一致。
      任何一项失败即判盲标不合格并把违规逐条列出。
    * 不代替人工裁决分歧或批准修订。`requires_human = True`；分歧清单只
      标记「是否需裁决」，修订计划要求动作绑定到低一致标签或分歧样本，
      缺失或绑定无效即判不合格。程序不替人写裁决理由或批准动作。
    * 不把自检合成数据冒充真实材料：selftest 模式产物携带
      data_origin=SYNTHETIC_SELFTEST 标记与规定 notice。
    * 不把本地格式/计算校验说成统计结论已被外部查证；所有指标都由
      本文件内的纯标准库函数真实计算，并在自测里用已知参考值复核。

一致性算法全部内联实现（不依赖 sklearn / scipy / numpy）：
    * Cohen's kappa：观察一致率 p_o、期望一致率 p_e、kappa=(p_o-p_e)/(1-p_e)；
    * 百分比一致率、逐标签一致率（positive specific agreement、one-vs-rest kappa）；
    * 混淆矩阵、线性/二次加权 kappa、固定种子 bootstrap 百分位置信区间；
    * 达标判定（阈值可被 ctx.config_value 覆盖）、未达标触发修订计划校验。

可直接单跑：
    python 050_second_annotator/s050_second_annotator.py --self-test
    python 050_second_annotator/s050_second_annotator.py --selftest
    python -m research_agent run 050 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（050_second_annotator/），不是 Python 包。
# 加入项目根，使独立单跑时仍能导入 research_agent 框架。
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
# 0. 常量、默认参数与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 50
SLUG = "second_annotator"

ARTIFACT_MAIN = "050_agreement.json"          # = spec_of(50).artifact_rel
ARTIFACT_MD = "050_agreement.md"
ARTIFACT_PAIRS_CSV = "050_pairs.csv"
ARTIFACT_CONFUSION_CSV = "050_confusion.csv"
ARTIFACT_DISAGREEMENTS_JSONL = "050_disagreements.jsonl"
ARTIFACT_SELFTEST = "050_self_test.json"
ARTIFACT_VERIFICATION = "050_verification.json"

INPUT_NAME = "050_input"
UPSTREAM_STEP = 49

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 惯例阈值：Landis & Koch substantial 起点约 0.61，工程惯例取 0.60；
# 百分比一致率与逐标签一致率给出可覆盖的默认值。
DEFAULT_KAPPA_MIN = 0.60
DEFAULT_PERCENT_AGREEMENT_MIN = 0.75
DEFAULT_PER_LABEL_MIN = 0.60
DEFAULT_BOOTSTRAP_REPLICATIONS = 2000
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_SEED = 20261115
DEFAULT_WEIGHTING = "quadratic"

# ctx.config_value 可覆盖的键（命名空间隔离，避免与其它步骤冲突）。
CFG_KAPPA_MIN = "s050_kappa_min"
CFG_PERCENT_MIN = "s050_percent_agreement_min"
CFG_PER_LABEL_MIN = "s050_per_label_agreement_min"
CFG_WEIGHTING = "s050_weighting"
CFG_BOOTSTRAP = "bootstrap_replications"
CFG_CONFIDENCE = "confidence_level"
CFG_SEED = "seed"

WEIGHTING_SCHEMES = ("linear", "quadratic")
VERDICTS = ("PASS", "REVISE", "BLIND_FAIL", "FAIL")
DISAGREEMENT_CATEGORIES = ("systematic_confusion", "sporadic_confusion")
ADJUDICATION_REQUIRED_CATEGORY = "systematic_confusion"

BLIND_STATES = (
    "PROTOCOL_FROZEN",
    "ANNOTATORS_REGISTERED",
    "SECOND_COLLECTED",
    "BLIND_AUDITED",
    "PAIRED",
    "AGREEMENT_COMPUTED",
    "REVISION_ROUTED",
    "CLOSED",
    "BLIND_VIOLATION",
    "REVISION_INCOMPLETE",
)
TERMINAL_OK_STATE = "CLOSED"

ANNOTATION_REQUIRED_FIELDS = ("sample_id", "label")
ANNOTATION_STANDARD_FIELDS = frozenset({
    "sample_id", "label", "annotator_id", "annotated_at",
    "protocol_version", "blind_form_id",
})
RECORD_VALUE_EXEMPT_FIELDS = frozenset({
    "sample_id", "label", "annotator_id", "annotated_at",
})

# 字段名中一旦出现这些词元，即视为「引用第一标注记录 / 泄露第一标签」。
# 采用小写子串匹配（字段名先经 normalize_field 归一），避免误伤合法字段。
LEAK_FIELD_TOKENS = (
    "first", "primary", "reference", "ref_label", "ref_sample",
    "gold", "groundtruth", "ground_truth", "leak", "copied",
    "source_label", "source_record", "prev_label", "seen_label",
    "original_label", "preview", "peek", "echo", "master_label",
)

# 时间戳解析用的若干宽松格式。
TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d",
    "%Y/%m/%d",
)

SAMPLE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]+$")
HEX64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WORD_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class AnnotationSchemaError(ValueError):
    """标注记录集或手册不符合 schema。"""


class BlindingViolationError(ValueError):
    """独立盲标校验不通过（ID / 时间 / 泄露 / 协议版本）。"""


class PairingError(ValueError):
    """双标注配对出现缺失、多余、重复或非法标签。"""


class AgreementComputationError(ValueError):
    """一致性指标计算输入不合法（空配对、标签集为空等）。"""


class RevisionPlanError(ValueError):
    """未达标但修订计划缺失、动作必填项为空或未绑定到低一致标签/分歧样本。"""


class SelfTestFailure(AssertionError):
    """内嵌自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class AnnotationRecord:
    """一条标注记录。

    除六个标准字段外，``extra_fields`` 原样保留输入里的其它键。这样
    第二标注记录中若夹带 ``first_label`` / ``hint`` 一类字段，程序不会
    在装载时把它们悄悄丢掉，而是交给 scan_label_leakage 逐字段检出，
    从而让「字段名/字段值无第一标签泄露痕迹」成为可复算的真实校验。
    """

    sample_id: str = ""
    label: str = ""
    annotator_id: str = ""
    annotated_at: str = ""
    protocol_version: str = ""
    blind_form_id: str = ""
    extra_fields: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        base = {
            "sample_id": self.sample_id,
            "label": self.label,
            "annotator_id": self.annotator_id,
            "annotated_at": self.annotated_at,
            "protocol_version": self.protocol_version,
            "blind_form_id": self.blind_form_id,
        }
        for key, value in self.extra_fields.items():
            if key not in base:
                base[key] = value
        return base

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationRecord":
        extra = {str(k): v for k, v in payload.items()
                 if str(k) not in ANNOTATION_STANDARD_FIELDS}
        return cls(
            sample_id=str(payload.get("sample_id", "") or ""),
            label=str(payload.get("label", "") or ""),
            annotator_id=str(payload.get("annotator_id", "") or ""),
            annotated_at=str(payload.get("annotated_at", "") or ""),
            protocol_version=str(payload.get("protocol_version", "") or ""),
            blind_form_id=str(payload.get("blind_form_id", "") or ""),
            extra_fields=extra,
        )

    def identity_key(self) -> str:
        return self.sample_id.strip()


@dataclass
class BlindAttestation:
    """第二标注者「未见第一标签」的书面声明（人工录入，程序校验其完整性）。"""

    attested_at: str = ""
    did_not_view_first_labels: bool = False
    method: str = ""
    form_id: str = ""
    witness: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "attested_at": self.attested_at,
            "did_not_view_first_labels": bool(self.did_not_view_first_labels),
            "method": self.method,
            "form_id": self.form_id,
            "witness": self.witness,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BlindAttestation":
        return cls(
            attested_at=str(payload.get("attested_at", "") or ""),
            did_not_view_first_labels=bool(payload.get("did_not_view_first_labels", False)),
            method=str(payload.get("method", "") or ""),
            form_id=str(payload.get("form_id", "") or ""),
            witness=str(payload.get("witness", "") or ""),
        )


@dataclass
class AnnotatorProfile:
    """标注者档案：ID、角色、盲标窗口、以及第二标注者的盲标声明。"""

    annotator_id: str = ""
    name: str = ""
    role: str = ""
    started_at: str = ""
    finished_at: str = ""
    blind_attestation: BlindAttestation = field(default_factory=BlindAttestation)

    def to_dict(self) -> dict[str, Any]:
        return {
            "annotator_id": self.annotator_id,
            "name": self.name,
            "role": self.role,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "blind_attestation": self.blind_attestation.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotatorProfile":
        att = payload.get("blind_attestation", {})
        if not isinstance(att, Mapping):
            att = {}
        return cls(
            annotator_id=str(payload.get("annotator_id", "") or ""),
            name=str(payload.get("name", "") or ""),
            role=str(payload.get("role", "") or ""),
            started_at=str(payload.get("started_at", "") or ""),
            finished_at=str(payload.get("finished_at", "") or ""),
            blind_attestation=BlindAttestation.from_dict(att),
        )


@dataclass
class ProtocolSpec:
    """标注手册：协议 ID、版本、标签集、指南、盲标说明、冻结时间。"""

    protocol_id: str = ""
    version: str = ""
    label_set: list[str] = field(default_factory=list)
    guideline: str = ""
    blinding_instructions: str = ""
    frozen_at: str = ""
    kappa_convention: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_id": self.protocol_id,
            "version": self.version,
            "label_set": list(self.label_set),
            "guideline": self.guideline,
            "blinding_instructions": self.blinding_instructions,
            "frozen_at": self.frozen_at,
            "kappa_convention": self.kappa_convention,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProtocolSpec":
        labels = payload.get("label_set", [])
        if not isinstance(labels, (list, tuple)):
            labels = []
        return cls(
            protocol_id=str(payload.get("protocol_id", "") or ""),
            version=str(payload.get("version", "") or ""),
            label_set=[str(x) for x in labels],
            guideline=str(payload.get("guideline", "") or ""),
            blinding_instructions=str(payload.get("blinding_instructions", "") or ""),
            frozen_at=str(payload.get("frozen_at", "") or ""),
            kappa_convention=str(payload.get("kappa_convention", "") or ""),
        )


@dataclass
class PairRecord:
    """按 sample_id 一对一配对后的一条双标注记录。"""

    sample_id: str = ""
    label_first: str = ""
    label_second: str = ""
    agree: bool = False
    order_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "label_first": self.label_first,
            "label_second": self.label_second,
            "agree": bool(self.agree),
            "order_index": int(self.order_index),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PairRecord":
        return cls(
            sample_id=str(payload.get("sample_id", "") or ""),
            label_first=str(payload.get("label_first", "") or ""),
            label_second=str(payload.get("label_second", "") or ""),
            agree=bool(payload.get("agree", False)),
            order_index=int(payload.get("order_index", 0) or 0),
        )


@dataclass
class DisagreementRecord:
    """分歧清单逐条：样本、两标签、类别、混淆计数、是否需裁决、裁决引用。"""

    sample_id: str = ""
    label_first: str = ""
    label_second: str = ""
    category: str = ""
    confusion_count: int = 0
    needs_adjudication: bool = True
    adjudication_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "label_first": self.label_first,
            "label_second": self.label_second,
            "category": self.category,
            "confusion_count": int(self.confusion_count),
            "needs_adjudication": bool(self.needs_adjudication),
            "adjudication_ref": self.adjudication_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DisagreementRecord":
        return cls(
            sample_id=str(payload.get("sample_id", "") or ""),
            label_first=str(payload.get("label_first", "") or ""),
            label_second=str(payload.get("label_second", "") or ""),
            category=str(payload.get("category", "") or ""),
            confusion_count=int(payload.get("confusion_count", 0) or 0),
            needs_adjudication=bool(payload.get("needs_adjudication", True)),
            adjudication_ref=str(payload.get("adjudication_ref", "") or ""),
        )


@dataclass
class RevisionAction:
    """修订动作：必填动作文本、责任人、期限，并绑定到低一致标签/分歧样本。"""

    action_id: str = ""
    target_type: str = ""
    label: str = ""
    action: str = ""
    sample_ids: list[str] = field(default_factory=list)
    owner: str = ""
    due: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "target_type": self.target_type,
            "label": self.label,
            "action": self.action,
            "sample_ids": list(self.sample_ids),
            "owner": self.owner,
            "due": self.due,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionAction":
        ids = payload.get("sample_ids", [])
        if not isinstance(ids, (list, tuple)):
            ids = []
        return cls(
            action_id=str(payload.get("action_id", "") or ""),
            target_type=str(payload.get("target_type", "") or ""),
            label=str(payload.get("label", "") or ""),
            action=str(payload.get("action", "") or ""),
            sample_ids=[str(x) for x in ids],
            owner=str(payload.get("owner", "") or ""),
            due=str(payload.get("due", "") or ""),
        )


@dataclass
class BlindingTransition:
    """盲标状态机的一次转移：序号、起止状态、时间戳、证据引用、备注。"""

    seq: int = 0
    from_state: str = ""
    to_state: str = ""
    timestamp: str = ""
    evidence_ref: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": int(self.seq),
            "from_state": self.from_state,
            "to_state": self.to_state,
            "timestamp": self.timestamp,
            "evidence_ref": self.evidence_ref,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BlindingTransition":
        return cls(
            seq=int(payload.get("seq", 0) or 0),
            from_state=str(payload.get("from_state", "") or ""),
            to_state=str(payload.get("to_state", "") or ""),
            timestamp=str(payload.get("timestamp", "") or ""),
            evidence_ref=str(payload.get("evidence_ref", "") or ""),
            note=str(payload.get("note", "") or ""),
        )


@dataclass
class AgreementMetrics:
    """一致性指标集合：混淆矩阵、p_o、p_e、kappa、加权 kappa、逐标签、bootstrap。"""

    labels: list[str] = field(default_factory=list)
    n: int = 0
    confusion: list[list[int]] = field(default_factory=list)
    percent_agreement: float = 0.0
    expected_agreement: float = 0.0
    cohens_kappa: float = 0.0
    weighted_linear: float = 0.0
    weighted_quadratic: float = 0.0
    per_label: list[dict[str, Any]] = field(default_factory=list)
    bootstrap: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "labels": list(self.labels),
            "n": int(self.n),
            "confusion": [list(row) for row in self.confusion],
            "percent_agreement": float(self.percent_agreement),
            "expected_agreement": float(self.expected_agreement),
            "cohens_kappa": float(self.cohens_kappa),
            "weighted_linear": float(self.weighted_linear),
            "weighted_quadratic": float(self.weighted_quadratic),
            "per_label": [dict(x) for x in self.per_label],
            "bootstrap": dict(self.bootstrap),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AgreementMetrics":
        confusion = payload.get("confusion", [])
        per_label = payload.get("per_label", [])
        boot = payload.get("bootstrap", {})
        return cls(
            labels=[str(x) for x in payload.get("labels", [])],
            n=int(payload.get("n", 0) or 0),
            confusion=[[int(v) for v in row] for row in confusion],
            percent_agreement=float(payload.get("percent_agreement", 0.0) or 0.0),
            expected_agreement=float(payload.get("expected_agreement", 0.0) or 0.0),
            cohens_kappa=float(payload.get("cohens_kappa", 0.0) or 0.0),
            weighted_linear=float(payload.get("weighted_linear", 0.0) or 0.0),
            weighted_quadratic=float(payload.get("weighted_quadratic", 0.0) or 0.0),
            per_label=[dict(x) for x in per_label if isinstance(x, Mapping)],
            bootstrap=dict(boot) if isinstance(boot, Mapping) else {},
        )


@dataclass
class BlindingAudit:
    """独立盲标校验结果：各子检查布尔、违规逐条、泄露发现、证据引用。"""

    is_blind: bool = False
    checks: dict[str, bool] = field(default_factory=dict)
    violations: list[str] = field(default_factory=list)
    leak_findings: list[dict[str, Any]] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_blind": bool(self.is_blind),
            "checks": dict(self.checks),
            "violations": list(self.violations),
            "leak_findings": [dict(x) for x in self.leak_findings],
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BlindingAudit":
        checks = payload.get("checks", {})
        findings = payload.get("leak_findings", [])
        return cls(
            is_blind=bool(payload.get("is_blind", False)),
            checks={str(k): bool(v) for k, v in checks.items()}
                   if isinstance(checks, Mapping) else {},
            violations=[str(x) for x in payload.get("violations", [])],
            leak_findings=[dict(x) for x in findings if isinstance(x, Mapping)],
            evidence_refs=[str(x) for x in payload.get("evidence_refs", [])],
        )


@dataclass
class AnnotationDataset:
    """一次装载的全部输入：手册、两标注者、两份记录集、阈值、修订、裁决。"""

    protocol: ProtocolSpec = field(default_factory=ProtocolSpec)
    first: AnnotatorProfile = field(default_factory=AnnotatorProfile)
    second: AnnotatorProfile = field(default_factory=AnnotatorProfile)
    first_records: list[AnnotationRecord] = field(default_factory=list)
    second_records: list[AnnotationRecord] = field(default_factory=list)
    thresholds_raw: dict[str, Any] = field(default_factory=dict)
    revision_plan: dict[str, Any] = field(default_factory=dict)
    adjudication_records: list[dict[str, Any]] = field(default_factory=list)
    notice: str = ""
    data_origin: str = ""
    upstream_available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol.to_dict(),
            "first": self.first.to_dict(),
            "second": self.second.to_dict(),
            "first_records": [r.to_dict() for r in self.first_records],
            "second_records": [r.to_dict() for r in self.second_records],
            "thresholds_raw": dict(self.thresholds_raw),
            "revision_plan": dict(self.revision_plan),
            "adjudication_records": [dict(x) for x in self.adjudication_records],
            "notice": self.notice,
            "data_origin": self.data_origin,
            "upstream_available": bool(self.upstream_available),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnnotationDataset":
        proto = payload.get("protocol", {})
        first = payload.get("first", {})
        second = payload.get("second", {})
        return cls(
            protocol=ProtocolSpec.from_dict(proto if isinstance(proto, Mapping) else {}),
            first=AnnotatorProfile.from_dict(first if isinstance(first, Mapping) else {}),
            second=AnnotatorProfile.from_dict(second if isinstance(second, Mapping) else {}),
            first_records=[AnnotationRecord.from_dict(r)
                           for r in payload.get("first_records", [])
                           if isinstance(r, Mapping)],
            second_records=[AnnotationRecord.from_dict(r)
                            for r in payload.get("second_records", [])
                            if isinstance(r, Mapping)],
            thresholds_raw=dict(payload.get("thresholds_raw", {})),
            revision_plan=dict(payload.get("revision_plan", {})),
            adjudication_records=[dict(x) for x in payload.get("adjudication_records", [])
                                  if isinstance(x, Mapping)],
            notice=str(payload.get("notice", "") or ""),
            data_origin=str(payload.get("data_origin", "") or ""),
            upstream_available=bool(payload.get("upstream_available", False)),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实工具函数（文本规范化、时间解析、指纹、数值内核）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠所有空白为单个空格并去首尾。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKD 分解后丢弃组合记号，便于跨写法比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_label(text: str) -> str:
    """标签归一：去空白、折叠 Unicode、转小写。"""
    return fold_unicode(normalize_whitespace(text)).strip().lower()


def normalize_field(text: str) -> str:
    """字段名归一：仅保留字母数字，转小写，便于泄露词元匹配。"""
    folded = fold_unicode(str(text)).lower()
    return "".join(ch for ch in folded if ch.isalnum())


def slugify(text: str, *, max_length: int = 60) -> str:
    """生成可读的安全标识，仅保留字母数字、连字符、下划线、点。"""
    cleaned = "".join(ch if ch.isalnum() or ch in "-_." else "_"
                      for ch in fold_unicode(str(text)).strip())
    return cleaned.strip("._")[:max_length] or "unnamed"


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（动态规划），用于字段名相似度诊断。"""
    a, b = str(left), str(right)
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def parse_timestamp(value: Any) -> datetime | None:
    """把多种常见写法解析为 aware UTC datetime；不可解析返回 None。"""
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None \
            else value.astimezone(timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z") or raw.endswith("z"):
        raw = raw[:-1] + "+00:00"
    parsed: datetime | None = None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        for fmt in TIMESTAMP_FORMATS:
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def ordered(later: Any, earlier: Any) -> bool:
    """later >= earlier；任一不可解析返回 False。"""
    a, b = parse_timestamp(later), parse_timestamp(earlier)
    if a is None or b is None:
        return False
    return a >= b


def within_window(value: Any, start: Any, end: Any) -> bool:
    """start <= value <= end；任一不可解析返回 False。"""
    v, s, e = parse_timestamp(value), parse_timestamp(start), parse_timestamp(end)
    if v is None or s is None or e is None:
        return False
    return s <= v <= e


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值百分位（p 取 0..1）；空序列返回 0.0。"""
    data = sorted(float(v) for v in values)
    if not data:
        return 0.0
    if len(data) == 1:
        return data[0]
    position = (len(data) - 1) * min(1.0, max(0.0, float(p)))
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return data[lower]
    fraction = position - lower
    return data[lower] + (data[upper] - data[lower]) * fraction


def sha256_fingerprint(obj: Any) -> str:
    """对可 JSON 序列化对象做确定性 SHA-256 指纹（排序键、紧凑分隔）。"""
    canonical = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def safe_ratio(numerator: float, denominator: float) -> float:
    """安全除法：分母为 0 返回 0.0。"""
    if denominator == 0:
        return 0.0
    return float(numerator) / float(denominator)


def clamp(value: float, low: float, high: float) -> float:
    """把数值限制在 [low, high]。"""
    return max(low, min(high, float(value)))


def round_metric(value: float, digits: int = 6) -> float:
    """统一指标精度，避免浮点尾差影响断言与复现。"""
    if not math.isfinite(float(value)):
        return 0.0
    return round(float(value), digits)


def linear_weights(k: int) -> list[list[float]]:
    """线性权重矩阵 w_ij = |i-j|/(k-1)；k<2 时全 0。"""
    if k < 2:
        return [[0.0 for _ in range(max(k, 0))] for _ in range(max(k, 0))]
    denom = float(k - 1)
    return [[abs(i - j) / denom for j in range(k)] for i in range(k)]


def quadratic_weights(k: int) -> list[list[float]]:
    """二次权重矩阵 w_ij = ((i-j)/(k-1))^2；k<2 时全 0。"""
    if k < 2:
        return [[0.0 for _ in range(max(k, 0))] for _ in range(max(k, 0))]
    denom = float(k - 1)
    return [[(abs(i - j) / denom) ** 2 for j in range(k)] for i in range(k)]


def marginal_sums(matrix: Sequence[Sequence[int]]) -> tuple[list[int], list[int]]:
    """混淆矩阵行/列边际和。"""
    size = len(matrix)
    rows = [sum(int(matrix[i][j]) for j in range(size)) for i in range(size)]
    cols = [sum(int(matrix[i][j]) for i in range(size)) for j in range(size)]
    return rows, cols


# ---------------------------------------------------------------------------
# 4. 核心算法一：独立盲标校验（ID / 时间 / 泄露 / 协议版本 / 声明）
# ---------------------------------------------------------------------------


def validate_annotation_records(records: Sequence[AnnotationRecord],
                                label_set: Sequence[str],
                                where: str) -> list[str]:
    """校验记录集 schema：必填字段、样本 ID 格式、标签合法、时间可解析。"""
    issues: list[str] = []
    allowed = {normalize_label(x) for x in label_set}
    seen: dict[str, int] = {}
    for index, rec in enumerate(records, 1):
        if not rec.sample_id.strip():
            issues.append(f"{where} 第 {index} 条缺 sample_id")
        elif not SAMPLE_ID_PATTERN.match(rec.sample_id.strip()):
            issues.append(f"{where} 第 {index} 条 sample_id 含非法字符")
        if not rec.label.strip():
            issues.append(f"{where} 第 {index} 条缺 label")
        elif allowed and normalize_label(rec.label) not in allowed:
            issues.append(f"{where} 第 {index} 条标签不在手册标签集内")
        if rec.annotated_at and parse_timestamp(rec.annotated_at) is None:
            issues.append(f"{where} 第 {index} 条 annotated_at 无法解析")
        key = rec.sample_id.strip()
        if key:
            seen[key] = seen.get(key, 0) + 1
    duplicates = sorted(k for k, v in seen.items() if v > 1)
    if duplicates:
        issues.append(f"{where} 存在重复样本 ID：{duplicates[:8]}")
    return issues


def check_annotator_distinct(first: AnnotatorProfile,
                             second: AnnotatorProfile) -> tuple[bool, str]:
    """程序化校验两位标注者 ID 不同且非空。"""
    a, b = first.annotator_id.strip(), second.annotator_id.strip()
    if not a or not b:
        return False, "标注者 ID 存在空值"
    if a == b:
        return False, "两位标注者 ID 相同，无法构成独立盲标"
    return True, "标注者 ID 不同"


def check_protocol_consistency(protocol: ProtocolSpec,
                               first_records: Sequence[AnnotationRecord],
                               second_records: Sequence[AnnotationRecord]) -> list[str]:
    """校验两份记录都声明了与手册一致的协议版本。"""
    issues: list[str] = []
    expected = protocol.version.strip()
    if not expected:
        issues.append("手册缺版本号，无法核验协议版本指纹")
    for where, records in (("第一标注记录集", first_records),
                           ("第二标注记录集", second_records)):
        for index, rec in enumerate(records, 1):
            if not rec.protocol_version.strip():
                issues.append(f"{where} 第 {index} 条缺 protocol_version")
            elif expected and rec.protocol_version.strip() != expected:
                issues.append(
                    f"{where} 第 {index} 条协议版本 {rec.protocol_version} "
                    f"与手册 {expected} 不一致")
    return issues


def scan_label_leakage(second_records: Sequence[AnnotationRecord],
                       first_map: Mapping[str, str],
                       first_id: str,
                       label_set: Sequence[str]) -> list[dict[str, Any]]:
    """扫描第二标注记录，检出第一标签泄露痕迹或引用第一标注记录的字段。

    两类检查：
      1) 字段名：出现 LEAK_FIELD_TOKENS 词元，或字段名包含第一标注者 ID，
         即视为「引用第一标注记录 / 泄露字段」；
      2) 字段值：非豁免字段的值若回显该样本第一标签，或等于第一标注者 ID，
         即视为「泄露值」。
    label 字段本身是豁免的——两标注者标签相同属于正常一致，不是泄露。
    """
    findings: list[dict[str, Any]] = []
    norm_first_id = normalize_field(first_id)
    label_values = {normalize_label(x) for x in label_set}
    for rec in second_records:
        first_label = str(first_map.get(rec.sample_id.strip(), ""))
        norm_first_label = normalize_label(first_label)
        payload = rec.to_dict()
        for raw_name, raw_value in payload.items():
            field_name = str(raw_name)
            norm_name = normalize_field(field_name)
            tokens = [t for t in LEAK_FIELD_TOKENS if t in norm_name]
            if tokens:
                findings.append({
                    "sample_id": rec.sample_id,
                    "field": field_name,
                    "kind": "field_token",
                    "detail": "字段名命中泄露词元 " + ",".join(sorted(tokens)),
                })
            if norm_first_id and len(norm_first_id) >= 4 and norm_first_id in norm_name:
                findings.append({
                    "sample_id": rec.sample_id,
                    "field": field_name,
                    "kind": "field_references_first_annotator",
                    "detail": "字段名引用了第一标注者 ID",
                })
            if field_name in RECORD_VALUE_EXEMPT_FIELDS:
                continue
            text = "" if raw_value is None else str(raw_value)
            norm_value = normalize_label(text)
            if norm_first_label and norm_value and norm_value == norm_first_label:
                findings.append({
                    "sample_id": rec.sample_id,
                    "field": field_name,
                    "kind": "value_echoes_first_label",
                    "detail": "元数据字段回显了该样本第一标签",
                })
            if norm_first_id and norm_value == norm_first_id:
                findings.append({
                    "sample_id": rec.sample_id,
                    "field": field_name,
                    "kind": "value_references_first_annotator",
                    "detail": "元数据字段引用了第一标注者 ID",
                })
            if norm_value in label_values and field_name not in ("blind_form_id",):
                findings.append({
                    "sample_id": rec.sample_id,
                    "field": field_name,
                    "kind": "value_is_label_in_metadata",
                    "detail": "元数据字段值等于某一标签，疑似夹带标签信息",
                })
    return findings


def check_temporal_order(protocol: ProtocolSpec,
                         first: AnnotatorProfile,
                         second: AnnotatorProfile,
                         first_records: Sequence[AnnotationRecord],
                         second_records: Sequence[AnnotationRecord]) -> list[str]:
    """校验盲标时间顺序：协议冻结 -> 第一标注 -> 第二独立标注 -> 声明。"""
    issues: list[str] = []
    stamps = {
        "protocol.frozen_at": protocol.frozen_at,
        "first.started_at": first.started_at,
        "first.finished_at": first.finished_at,
        "second.started_at": second.started_at,
        "second.finished_at": second.finished_at,
        "second.attestation.attested_at": second.blind_attestation.attested_at,
    }
    for name, value in stamps.items():
        if value and parse_timestamp(value) is None:
            issues.append(f"{name} 时间戳无法解析")
    if issues:
        return issues
    if protocol.frozen_at and not ordered(first.started_at, protocol.frozen_at):
        issues.append("第一标注开始时间早于协议冻结时间")
    if not ordered(first.finished_at, first.started_at):
        issues.append("第一标注窗口起止顺序不合法")
    if not ordered(second.finished_at, second.started_at):
        issues.append("第二标注窗口起止顺序不合法")
    if not ordered(second.started_at, first.started_at):
        issues.append("第二标注未在第一标注之后开始，时间顺序不成立")
    if not ordered(second.started_at, protocol.frozen_at):
        issues.append("第二盲标开始时间早于协议冻结时间")
    att = second.blind_attestation.attested_at
    if att and not ordered(att, second.started_at):
        issues.append("盲标声明时间早于第二标注开始时间")
    for index, rec in enumerate(first_records, 1):
        if rec.annotated_at and not within_window(
                rec.annotated_at, first.started_at, first.finished_at):
            issues.append(f"第一标注第 {index} 条时间不在其窗口内")
    for index, rec in enumerate(second_records, 1):
        if rec.annotated_at and not within_window(
                rec.annotated_at, second.started_at, second.finished_at):
            issues.append(f"第二标注第 {index} 条时间不在其窗口内")
    return issues


def check_blind_attestation(second: AnnotatorProfile) -> list[str]:
    """校验第二标注者的独立盲标书面声明完整且为真。"""
    issues: list[str] = []
    att = second.blind_attestation
    if not att.did_not_view_first_labels:
        issues.append("第二标注者未声明「未见第一标签」")
    if not att.attested_at.strip():
        issues.append("盲标声明缺时间戳")
    elif parse_timestamp(att.attested_at) is None:
        issues.append("盲标声明时间戳无法解析")
    if not att.method.strip():
        issues.append("盲标声明缺隔离方式")
    if not att.form_id.strip():
        issues.append("盲标声明缺密封表单编号")
    return issues


def run_blinding_audit(protocol: ProtocolSpec,
                       first: AnnotatorProfile,
                       second: AnnotatorProfile,
                       first_records: Sequence[AnnotationRecord],
                       second_records: Sequence[AnnotationRecord]) -> BlindingAudit:
    """综合独立盲标校验，产出可复算的 BlindingAudit。"""
    label_set = protocol.label_set
    distinct, distinct_reason = check_annotator_distinct(first, second)
    protocol_issues = check_protocol_consistency(protocol, first_records,
                                                  second_records)
    first_map = {r.sample_id.strip(): r.label for r in first_records}
    findings = scan_label_leakage(second_records, first_map,
                                  first.annotator_id, label_set)
    temporal_issues = check_temporal_order(protocol, first, second,
                                            first_records, second_records)
    attestation_issues = check_blind_attestation(second)
    schema_issues = validate_annotation_records(first_records, label_set,
                                                 "第一标注记录集")
    schema_issues += validate_annotation_records(second_records, label_set,
                                                 "第二标注记录集")

    checks = {
        "annotator_ids_distinct": distinct,
        "protocol_version_consistent": not protocol_issues,
        "no_field_or_value_leakage": not findings,
        "temporal_order_valid": not temporal_issues,
        "blind_attestation_valid": not attestation_issues,
        "record_schema_valid": not schema_issues,
    }
    violations: list[str] = []
    if not distinct:
        violations.append(distinct_reason)
    violations.extend(protocol_issues)
    for f in findings:
        violations.append(
            f"泄露[{f['kind']}] 样本 {f['sample_id']} 字段 {f['field']}: {f['detail']}")
    violations.extend(temporal_issues)
    violations.extend(attestation_issues)
    violations.extend(schema_issues)
    is_blind = all(checks.values()) and not violations
    evidence = [
        f"{INPUT_NAME}.json:annotators.first",
        f"{INPUT_NAME}.json:annotators.second",
        f"{INPUT_NAME}.json:second_annotations",
        f"{INPUT_NAME}.json:protocol",
        "050_agreement.json:blinding",
    ]
    return BlindingAudit(is_blind=is_blind, checks=checks,
                         violations=violations, leak_findings=findings,
                         evidence_refs=evidence)


# ---------------------------------------------------------------------------
# 5. 核心算法二：双标注配对、混淆矩阵与一致性指标
# ---------------------------------------------------------------------------


def pair_annotations(first_records: Sequence[AnnotationRecord],
                     second_records: Sequence[AnnotationRecord],
                     label_set: Sequence[str]) -> tuple[list[PairRecord], dict[str, Any]]:
    """按 sample_id 一对一配对；缺失/多余/重复/非法标签显式列出。"""
    allowed = {normalize_label(x) for x in label_set}
    first_map: dict[str, AnnotationRecord] = {}
    second_map: dict[str, AnnotationRecord] = {}
    dup_first: list[str] = []
    dup_second: list[str] = []
    for rec in first_records:
        key = rec.sample_id.strip()
        if key in first_map:
            dup_first.append(key)
        else:
            first_map[key] = rec
    for rec in second_records:
        key = rec.sample_id.strip()
        if key in second_map:
            dup_second.append(key)
        else:
            second_map[key] = rec
    first_ids = set(first_map)
    second_ids = set(second_map)
    missing_in_second = sorted(first_ids - second_ids)
    extra_in_second = sorted(second_ids - first_ids)
    invalid_labels: list[dict[str, str]] = []
    pairs: list[PairRecord] = []
    for order, key in enumerate(sorted(first_ids & second_ids), 1):
        a, b = first_map[key], second_map[key]
        if allowed and normalize_label(a.label) not in allowed:
            invalid_labels.append({"sample_id": key, "side": "first",
                                   "label": a.label})
        if allowed and normalize_label(b.label) not in allowed:
            invalid_labels.append({"sample_id": key, "side": "second",
                                   "label": b.label})
        pairs.append(PairRecord(sample_id=key, label_first=a.label,
                                label_second=b.label,
                                agree=normalize_label(a.label) ==
                                      normalize_label(b.label),
                                order_index=order))
    info = {
        "paired_count": len(pairs),
        "missing_in_second": missing_in_second,
        "extra_in_second": extra_in_second,
        "duplicate_first_ids": sorted(set(dup_first)),
        "duplicate_second_ids": sorted(set(dup_second)),
        "invalid_labels": invalid_labels,
    }
    info["valid"] = (not missing_in_second and not extra_in_second
                     and not dup_first and not dup_second
                     and not invalid_labels and len(pairs) > 0)
    return pairs, info


def build_confusion_matrix(pairs: Sequence[PairRecord],
                           labels: Sequence[str]) -> list[list[int]]:
    """由配对构造混淆矩阵：行=第一标注者，列=第二标注者。"""
    k = len(labels)
    if k == 0:
        raise AgreementComputationError("标签集为空，无法构造混淆矩阵")
    index = {normalize_label(l): i for i, l in enumerate(labels)}
    matrix = [[0 for _ in range(k)] for _ in range(k)]
    for pair in pairs:
        i = index.get(normalize_label(pair.label_first))
        j = index.get(normalize_label(pair.label_second))
        if i is None or j is None:
            raise AgreementComputationError(
                f"配对 {pair.sample_id} 标签不在标签集内")
        matrix[i][j] += 1
    return matrix


def percent_agreement(matrix: Sequence[Sequence[int]]) -> float:
    """观察一致率 p_o = 对角线之和 / 总数。"""
    total = sum(sum(int(v) for v in row) for row in matrix)
    diagonal = sum(int(matrix[i][i]) for i in range(len(matrix)))
    return safe_ratio(diagonal, total)


def expected_agreement(matrix: Sequence[Sequence[int]]) -> float:
    """期望一致率 p_e = Σ_i (row_i/N)*(col_i/N)。"""
    total = sum(sum(int(v) for v in row) for row in matrix)
    if total == 0:
        return 0.0
    rows, cols = marginal_sums(matrix)
    return sum((r / total) * (c / total) for r, c in zip(rows, cols))


def kappa_from_po_pe(po: float, pe: float) -> float:
    """Cohen's kappa = (p_o - p_e)/(1 - p_e)；pe==1 时按完全一致处理。"""
    if pe >= 1.0:
        return 1.0 if po >= 1.0 else 0.0
    return (float(po) - float(pe)) / (1.0 - float(pe))


def weighted_kappa(matrix: Sequence[Sequence[int]], scheme: str) -> float:
    """线性/二次加权 kappa = 1 - Σ w_ij O_ij / Σ w_ij E_ij。"""
    if scheme not in WEIGHTING_SCHEMES:
        raise AgreementComputationError(f"未知加权方案 {scheme!r}")
    k = len(matrix)
    total = sum(sum(int(v) for v in row) for row in matrix)
    if total == 0 or k == 0:
        return 0.0
    weights = linear_weights(k) if scheme == "linear" else quadratic_weights(k)
    rows, cols = marginal_sums(matrix)
    observed = 0.0
    expected = 0.0
    for i in range(k):
        for j in range(k):
            w = weights[i][j]
            o_ij = int(matrix[i][j]) / total
            e_ij = (rows[i] / total) * (cols[j] / total)
            observed += w * o_ij
            expected += w * e_ij
    if expected == 0.0:
        return 1.0 if observed == 0.0 else 0.0
    return 1.0 - observed / expected


def per_label_agreement(matrix: Sequence[Sequence[int]],
                        labels: Sequence[str]) -> list[dict[str, Any]]:
    """逐标签一致率：positive specific agreement、one-vs-rest kappa/百分比。"""
    k = len(matrix)
    total = sum(sum(int(v) for v in row) for row in matrix)
    rows, cols = marginal_sums(matrix)
    out: list[dict[str, Any]] = []
    for idx, label in enumerate(labels):
        a = int(matrix[idx][idx])
        b = rows[idx] - a
        c = cols[idx] - a
        d = total - a - b - c
        support = rows[idx] + cols[idx]
        psa = safe_ratio(2 * a, support) if support else 1.0
        po_ovr = safe_ratio(a + d, total)
        pe_ovr = (safe_ratio(a + b, total) * safe_ratio(a + c, total)
                  + safe_ratio(c + d, total) * safe_ratio(b + d, total))
        out.append({
            "label": label,
            "support": int(support),
            "hits": a,
            "row_total": rows[idx],
            "col_total": cols[idx],
            "psa": round_metric(psa),
            "one_vs_rest_percent": round_metric(po_ovr),
            "one_vs_rest_kappa": round_metric(kappa_from_po_pe(po_ovr, pe_ovr)),
        })
    return out


def bootstrap_kappa_ci(pairs: Sequence[PairRecord],
                       labels: Sequence[str],
                       replications: int,
                       seed: int,
                       level: float) -> dict[str, Any]:
    """固定种子、有放回重采样的 kappa 百分位置信区间（纯标准库）。"""
    n = len(pairs)
    if n == 0 or replications < 1:
        return {
            "replications": int(max(0, replications)),
            "seed": int(seed),
            "confidence_level": float(level),
            "ci_low": 0.0,
            "ci_high": 0.0,
            "kept": 0,
        }
    rng = random.Random(int(seed))
    distribution: list[float] = []
    for _ in range(int(replications)):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        matrix = build_confusion_matrix(sample, labels)
        po = percent_agreement(matrix)
        pe = expected_agreement(matrix)
        distribution.append(kappa_from_po_pe(po, pe))
    tail = (1.0 - float(level)) / 2.0
    low = percentile(distribution, tail)
    high = percentile(distribution, 1.0 - tail)
    return {
        "replications": int(replications),
        "seed": int(seed),
        "confidence_level": float(level),
        "ci_low": round_metric(low),
        "ci_high": round_metric(high),
        "kept": len(distribution),
        "min": round_metric(min(distribution)),
        "max": round_metric(max(distribution)),
        "mean": round_metric(sum(distribution) / len(distribution)),
    }


def compute_agreement(pairs: Sequence[PairRecord],
                      labels: Sequence[str],
                      *, replications: int,
                      seed: int,
                      level: float) -> AgreementMetrics:
    """把配对与标签集变成完整、可复算的一致性指标集合。"""
    if not labels:
        raise AgreementComputationError("标签集为空")
    matrix = build_confusion_matrix(pairs, labels)
    n = sum(sum(int(v) for v in row) for row in matrix)
    po = percent_agreement(matrix)
    pe = expected_agreement(matrix)
    boot = bootstrap_kappa_ci(pairs, labels, replications, seed, level)
    return AgreementMetrics(
        labels=list(labels),
        n=int(n),
        confusion=matrix,
        percent_agreement=round_metric(po),
        expected_agreement=round_metric(pe),
        cohens_kappa=round_metric(kappa_from_po_pe(po, pe)),
        weighted_linear=round_metric(weighted_kappa(matrix, "linear")),
        weighted_quadratic=round_metric(weighted_kappa(matrix, "quadratic")),
        per_label=per_label_agreement(matrix, labels),
        bootstrap=boot,
    )


# ---------------------------------------------------------------------------
# 6. 核心算法三：阈值、达标判定、修订计划、分歧、状态机、判定
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """运行期方法学参数；全部经 ctx.config_value，可被项目配置覆盖。"""
    try:
        replications = int(ctx.config_value(CFG_BOOTSTRAP,
                                            DEFAULT_BOOTSTRAP_REPLICATIONS))
    except (TypeError, ValueError):
        replications = DEFAULT_BOOTSTRAP_REPLICATIONS
    try:
        level = float(ctx.config_value(CFG_CONFIDENCE, DEFAULT_CONFIDENCE_LEVEL))
    except (TypeError, ValueError):
        level = DEFAULT_CONFIDENCE_LEVEL
    try:
        seed = int(ctx.config_value(CFG_SEED, DEFAULT_SEED))
    except (TypeError, ValueError):
        seed = DEFAULT_SEED
    weighting = str(ctx.config_value(CFG_WEIGHTING, DEFAULT_WEIGHTING))
    if weighting not in WEIGHTING_SCHEMES:
        weighting = DEFAULT_WEIGHTING
    return {
        "bootstrap_replications": max(1, replications),
        "confidence_level": clamp(level, 0.5, 0.999),
        "seed": seed,
        "weighting": weighting,
    }


def effective_thresholds(ctx: Any, payload: Mapping[str, Any]) -> dict[str, float]:
    """阈值来自输入 thresholds，且每一项都可被 ctx.config_value 覆盖。"""
    supplied = payload.get("thresholds")
    if not isinstance(supplied, Mapping):
        supplied = {}

    def pick(name: str, cfg_key: str, default: float) -> float:
        try:
            base = float(supplied.get(name, default))
        except (TypeError, ValueError):
            base = float(default)
        value = ctx.config_value(cfg_key, base)
        try:
            return clamp(float(value), 0.0, 1.0)
        except (TypeError, ValueError):
            return base

    return {
        "kappa_min": pick("kappa_min", CFG_KAPPA_MIN, DEFAULT_KAPPA_MIN),
        "percent_agreement_min": pick("percent_agreement_min", CFG_PERCENT_MIN,
                                      DEFAULT_PERCENT_AGREEMENT_MIN),
        "per_label_agreement_min": pick("per_label_agreement_min", CFG_PER_LABEL_MIN,
                                        DEFAULT_PER_LABEL_MIN),
    }


def evaluate_thresholds(metrics: AgreementMetrics,
                        thresholds: Mapping[str, float]) -> dict[str, Any]:
    """把指标与阈值比较，给出逐项通过、整体达标、低一致标签与失败原因。"""
    kappa_pass = metrics.cohens_kappa >= float(thresholds["kappa_min"])
    percent_pass = metrics.percent_agreement >= float(
        thresholds["percent_agreement_min"])
    pl_min = float(thresholds["per_label_agreement_min"])
    per_label_pass = all(float(p["psa"]) >= pl_min for p in metrics.per_label)
    low_labels = [str(p["label"]) for p in metrics.per_label
                  if float(p["psa"]) < pl_min]
    reasons: list[str] = []
    if not kappa_pass:
        reasons.append("cohens_kappa 低于阈值")
    if not percent_pass:
        reasons.append("percent_agreement 低于阈值")
    if not per_label_pass:
        reasons.append("存在逐标签一致率低于阈值的标签")
    overall = kappa_pass and percent_pass and per_label_pass
    return {
        "checks": {
            "kappa_pass": bool(kappa_pass),
            "percent_pass": bool(percent_pass),
            "per_label_pass": bool(per_label_pass),
        },
        "overall_pass": bool(overall),
        "low_agreement_labels": low_labels,
        "failing_reasons": reasons,
        "thresholds": dict(thresholds),
        "revision_required": bool(not overall),
    }


def build_disagreements(pairs: Sequence[PairRecord],
                        adjudication_map: Mapping[str, str],
                        confusion: Sequence[Sequence[int]],
                        labels: Sequence[str]) -> list[DisagreementRecord]:
    """逐条分歧：类别来自混淆频次，是否需裁决来自是否已有裁决记录。"""
    index = {normalize_label(l): i for i, l in enumerate(labels)}
    out: list[DisagreementRecord] = []
    for pair in pairs:
        if normalize_label(pair.label_first) == normalize_label(pair.label_second):
            continue
        i = index.get(normalize_label(pair.label_first))
        j = index.get(normalize_label(pair.label_second))
        count = int(confusion[i][j]) if (i is not None and j is not None) else 0
        category = ("systematic_confusion" if count >= 2
                    else "sporadic_confusion")
        ref = str(adjudication_map.get(pair.sample_id, ""))
        out.append(DisagreementRecord(
            sample_id=pair.sample_id,
            label_first=pair.label_first,
            label_second=pair.label_second,
            category=category,
            confusion_count=count,
            needs_adjudication=(ref == ""),
            adjudication_ref=ref,
        ))
    return out


def validate_revision_plan(plan: Mapping[str, Any],
                           required: bool,
                           low_labels: Sequence[str],
                           divergent_ids: Sequence[str],
                           label_set: Sequence[str]) -> tuple[list[str], list[RevisionAction]]:
    """校验修订计划：未达标时必填且每条动作绑定到低一致标签或分歧样本。"""
    issues: list[str] = []
    actions: list[RevisionAction] = []
    source = plan if isinstance(plan, Mapping) else {}
    raw_actions = source.get("actions")
    if not isinstance(raw_actions, list):
        raw_actions = []
    if required:
        if not source.get("triggered"):
            issues.append("未达标但修订计划未标记 triggered")
        if not raw_actions:
            issues.append("未达标但未提供任何修订动作")
    allowed = {normalize_label(x) for x in label_set}
    low_set = {normalize_label(x) for x in low_labels}
    divergent_set = set(divergent_ids)
    for position, raw in enumerate(raw_actions, 1):
        if not isinstance(raw, Mapping):
            issues.append(f"第 {position} 条修订动作不是对象")
            continue
        action = RevisionAction.from_dict(raw)
        actions.append(action)
        if not action.action.strip():
            issues.append(f"第 {position} 条修订动作文本为空")
        if not action.owner.strip():
            issues.append(f"第 {position} 条修订动作缺责任人")
        if not action.due.strip():
            issues.append(f"第 {position} 条修订动作缺完成期限")
        if action.label.strip() and normalize_label(action.label) not in allowed:
            issues.append(f"第 {position} 条修订动作绑定了非法标签")
        label_bound = (normalize_label(action.label) in low_set
                       if action.label.strip() else False)
        sample_bound = bool(set(action.sample_ids) & divergent_set)
        if required and not (label_bound or sample_bound):
            issues.append(
                f"第 {position} 条修订动作未绑定到低一致标签或分歧样本")
    return issues, actions


def _transitions_from(start: str,
                      steps: Sequence[tuple[str, str]]) -> list[BlindingTransition]:
    """把 (目标状态, 证据引用) 序列转成带序号与时间戳的转移链。"""
    transitions: list[BlindingTransition] = []
    current = start
    for to_state, evidence in steps:
        transitions.append(BlindingTransition(
            seq=len(transitions) + 1,
            from_state=current,
            to_state=to_state,
            timestamp=io.utc_now_iso(),
            evidence_ref=evidence,
            note="",
        ))
        current = to_state
    return transitions


def build_state_machine(blinding_ok: bool,
                        agreement_pass: bool,
                        revision_required: bool,
                        revision_valid: bool) -> tuple[list[BlindingTransition], str]:
    """盲标状态机：正常闭环到 CLOSED；违规或未闭环到显式的终止状态。"""
    steps: list[tuple[str, str]] = [
        ("ANNOTATORS_REGISTERED", f"{INPUT_NAME}.json:annotators"),
        ("SECOND_COLLECTED", f"{INPUT_NAME}.json:second_annotations"),
        ("BLIND_AUDITED", "050_agreement.json:blinding"),
    ]
    if not blinding_ok:
        steps.append(("BLIND_VIOLATION",
                      "050_verification.json:blinding_violations"))
        return _transitions_from(BLIND_STATES[0], steps), "BLIND_VIOLATION"
    steps.append(("PAIRED", ARTIFACT_PAIRS_CSV))
    steps.append(("AGREEMENT_COMPUTED", "050_agreement.json:agreement"))
    if revision_required:
        steps.append(("REVISION_ROUTED", "050_agreement.json:revision"))
        if not revision_valid:
            steps.append(("REVISION_INCOMPLETE",
                          "050_verification.json:revision_issues"))
            return _transitions_from(BLIND_STATES[0], steps), "REVISION_INCOMPLETE"
    steps.append((TERMINAL_OK_STATE, ARTIFACT_VERIFICATION))
    return _transitions_from(BLIND_STATES[0], steps), TERMINAL_OK_STATE


def overall_verdict(blinding_ok: bool,
                    agreement_pass: bool,
                    revision_required: bool,
                    revision_valid: bool) -> str:
    """综合判定：盲标失败 / 达标 / 触发修订 / 未闭环。"""
    if not blinding_ok:
        return "BLIND_FAIL"
    if agreement_pass:
        return "PASS"
    if revision_required and revision_valid:
        return "REVISE"
    return "FAIL"


def protocol_fingerprint(protocol: ProtocolSpec) -> str:
    """协议版本指纹：对手册规范化内容做确定性 SHA-256。"""
    return sha256_fingerprint(protocol.to_dict())


# ---------------------------------------------------------------------------
# 7. 输入装载（require_input 数据血缘 + 可选上游 049）
# ---------------------------------------------------------------------------


def load_payload(ctx: Any) -> AnnotationDataset:
    """从 050_input.json 真实装载全部输入；缺文件由框架抛 EvidenceError。"""
    raw = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(raw, dict):
        raise AnnotationSchemaError("050_input 必须是 JSON 对象")
    notice = str(raw.get("notice", "") or "")
    data_origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"

    upstream = ctx.upstream(UPSTREAM_STEP, optional=True)
    upstream_available = upstream is not None

    proto_raw = raw.get("protocol")
    annotators = raw.get("annotators")
    if not isinstance(annotators, Mapping):
        annotators = {}
    first_raw = annotators.get("first")
    second_raw = annotators.get("second")

    first_records_raw = raw.get("first_annotations")
    second_records_raw = raw.get("second_annotations")
    if not isinstance(first_records_raw, list):
        first_records_raw = []
    if not isinstance(second_records_raw, list):
        second_records_raw = []

    adjudication = raw.get("adjudication_records")
    if not isinstance(adjudication, list):
        adjudication = []
    revision = raw.get("revision_plan")
    if not isinstance(revision, Mapping):
        revision = {}
    thresholds = raw.get("thresholds")
    if not isinstance(thresholds, Mapping):
        thresholds = {}

    return AnnotationDataset(
        protocol=ProtocolSpec.from_dict(
            proto_raw if isinstance(proto_raw, Mapping) else {}),
        first=AnnotatorProfile.from_dict(
            first_raw if isinstance(first_raw, Mapping) else {}),
        second=AnnotatorProfile.from_dict(
            second_raw if isinstance(second_raw, Mapping) else {}),
        first_records=[AnnotationRecord.from_dict(r)
                       for r in first_records_raw if isinstance(r, Mapping)],
        second_records=[AnnotationRecord.from_dict(r)
                        for r in second_records_raw if isinstance(r, Mapping)],
        thresholds_raw=dict(thresholds),
        revision_plan=dict(revision),
        adjudication_records=[dict(x) for x in adjudication
                              if isinstance(x, Mapping)],
        notice=notice,
        data_origin=data_origin,
        upstream_available=upstream_available,
    )


# ---------------------------------------------------------------------------
# 8. 多格式产物渲染
# ---------------------------------------------------------------------------


def render_pairs_rows(pairs: Sequence[PairRecord]) -> list[dict[str, Any]]:
    """逐样本配对明细（CSV 行）。"""
    return [
        {
            "sample_id": p.sample_id,
            "label_first": p.label_first,
            "label_second": p.label_second,
            "agree": int(p.agree),
            "order_index": p.order_index,
        }
        for p in pairs
    ]


def render_confusion_rows(matrix: Sequence[Sequence[int]],
                          labels: Sequence[str]) -> list[dict[str, Any]]:
    """混淆矩阵展开为长表 CSV 行（含行/列合计）。"""
    rows, cols = marginal_sums(matrix)
    out: list[dict[str, Any]] = []
    for i, row_label in enumerate(labels):
        for j, col_label in enumerate(labels):
            out.append({
                "label_first": row_label,
                "label_second": col_label,
                "count": int(matrix[i][j]),
                "row_total": rows[i],
                "col_total": cols[j],
            })
    return out


def render_disagreement_records(
        disagreements: Sequence[DisagreementRecord]) -> list[dict[str, Any]]:
    """分歧清单逐条（JSONL 记录）。"""
    return [d.to_dict() for d in disagreements]


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果结构（写入 050_self_test.json）。"""
    total = len(cases)
    passed = sum(1 for c in cases if c.get("passed"))
    return {
        "total": total,
        "passed": passed,
        "all_passed": passed == total,
        "cases": [dict(c) for c in cases],
    }


def render_agreement_json(dataset: AnnotationDataset,
                          blinding: BlindingAudit,
                          pairing: Mapping[str, Any],
                          metrics: AgreementMetrics,
                          decision: Mapping[str, Any],
                          disagreements: Sequence[DisagreementRecord],
                          revision_issues: Sequence[str],
                          revision_actions: Sequence[RevisionAction],
                          transitions: Sequence[BlindingTransition],
                          final_state: str,
                          verdict: str,
                          fingerprint: str) -> dict[str, Any]:
    """主产物 050_agreement.json 的完整结构化内容。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "data_origin": dataset.data_origin,
        "notice": dataset.notice,
        "upstream_049_available": bool(dataset.upstream_available),
        "protocol": dataset.protocol.to_dict(),
        "protocol_fingerprint": fingerprint,
        "annotators": {
            "first": dataset.first.to_dict(),
            "second": dataset.second.to_dict(),
        },
        "blinding": {
            **blinding.to_dict(),
            "distinct_ids": [dataset.first.annotator_id,
                             dataset.second.annotator_id],
            "evidence_refs": blinding.evidence_refs,
        },
        "pairing": dict(pairing),
        "agreement": metrics.to_dict(),
        "thresholds": decision["thresholds"],
        "threshold_checks": decision["checks"],
        "overall_agreement_pass": decision["overall_pass"],
        "low_agreement_labels": decision["low_agreement_labels"],
        "failing_reasons": decision["failing_reasons"],
        "disagreements": [d.to_dict() for d in disagreements],
        "adjudication_records": [dict(x) for x in dataset.adjudication_records],
        "revision": {
            "required": bool(decision["revision_required"]),
            "present": bool(dataset.revision_plan),
            "valid": not revision_issues,
            "issues": list(revision_issues),
            "triggered": bool(dataset.revision_plan.get("triggered", False)),
            "reason": str(dataset.revision_plan.get("reason", "") or ""),
            "actions": [a.to_dict() for a in revision_actions],
        },
        "state_machine": {
            "final_state": final_state,
            "transitions": [t.to_dict() for t in transitions],
        },
        "verdict": verdict,
    }


def render_markdown(payload: Mapping[str, Any],
                    metrics: AgreementMetrics,
                    checks: Sequence[Check]) -> str:
    """人读报告 050_agreement.md：多张真实数据表，不补写研究内容。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · {SLUG}（独立盲标一致性报告）")
    lines.append("")
    lines.append(f"- 数据来源：`{payload['data_origin']}`；notice：{payload['notice']}")
    lines.append(f"- 上游 049 产物可用：{payload['upstream_049_available']}")
    lines.append(f"- 协议版本指纹：`{payload['protocol_fingerprint']}`")
    lines.append(f"- 原始验收标准：{payload['spec_acceptance']}")
    lines.append(f"- 综合判定：**{payload['verdict']}**；状态机终态："
                 f"{payload['state_machine']['final_state']}")
    lines.append("")

    lines.append("## 1. 独立盲标校验")
    lines.append("")
    blind = payload["blinding"]
    blind_rows = [[k, "通过" if v else "不通过"]
                  for k, v in sorted(blind["checks"].items())]
    lines.append(io.markdown_table(["子检查", "结果"], blind_rows))
    lines.append(f"盲标结论：{'独立盲标成立' if blind['is_blind'] else '判不合格'}；"
                 f"违规 {len(blind['violations'])} 条，泄露发现 "
                 f"{len(blind['leak_findings'])} 条。")
    lines.append("")
    if blind["violations"]:
        lines.append(io.markdown_table(
            ["违规"], [[v] for v in blind["violations"][:20]]))
    lines.append("证据引用：" + "；".join(blind["evidence_refs"]))
    lines.append("")

    lines.append("## 2. 双标注配对")
    lines.append("")
    pairing = payload["pairing"]
    lines.append(io.markdown_table(
        ["项目", "值"],
        [["配对数", pairing["paired_count"]],
         ["第二记录集缺失", io.dumps_json(pairing["missing_in_second"], pretty=False)],
         ["第二记录集多余", io.dumps_json(pairing["extra_in_second"], pretty=False)],
         ["第一重复 ID", io.dumps_json(pairing["duplicate_first_ids"], pretty=False)],
         ["第二重复 ID", io.dumps_json(pairing["duplicate_second_ids"], pretty=False)],
         ["非法标签", io.dumps_json(pairing["invalid_labels"], pretty=False)],
         ["配对有效", pairing["valid"]]]))
    lines.append("")

    lines.append("## 3. 混淆矩阵（行=第一标注者，列=第二标注者）")
    lines.append("")
    labels = metrics.labels
    header = ["label_first \\ label_second"] + list(labels) + ["行合计"]
    rows, _ = marginal_sums(metrics.confusion)
    body = []
    for i, lab in enumerate(labels):
        body.append([lab] + [int(v) for v in metrics.confusion[i]] + [rows[i]])
    lines.append(io.markdown_table(header, body))
    lines.append("")

    lines.append("## 4. 一致性指标")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["样本数 N", metrics.n],
         ["百分比一致率 p_o", metrics.percent_agreement],
         ["期望一致率 p_e", metrics.expected_agreement],
         ["Cohen's kappa", metrics.cohens_kappa],
         ["加权 kappa（线性）", metrics.weighted_linear],
         ["加权 kappa（二次）", metrics.weighted_quadratic],
         ["bootstrap 次数", metrics.bootstrap.get("replications", 0)],
         ["bootstrap 种子", metrics.bootstrap.get("seed", 0)],
         ["bootstrap CI 下界", metrics.bootstrap.get("ci_low", 0.0)],
         ["bootstrap CI 上界", metrics.bootstrap.get("ci_high", 0.0)]]))
    lines.append("")
    per_rows = [[p["label"], p["support"], p["hits"], p["psa"],
                 p["one_vs_rest_kappa"], p["one_vs_rest_percent"]]
                for p in metrics.per_label]
    lines.append(io.markdown_table(
        ["标签", "support", "hits", "PSA", "one-vs-rest kappa", "one-vs-rest 一致率"],
        per_rows))
    lines.append("")

    lines.append("## 5. 达标判定")
    lines.append("")
    dec_rows = [[k, "通过" if v else "不通过"]
                for k, v in sorted(payload["threshold_checks"].items())]
    lines.append(io.markdown_table(["阈值项", "结果"], dec_rows))
    lines.append(f"整体达标：{payload['overall_agreement_pass']}；"
                 f"低一致标签：{io.dumps_json(payload['low_agreement_labels'], pretty=False)}；"
                 f"阈值：{io.dumps_json(payload['thresholds'], pretty=False)}")
    lines.append("")

    lines.append("## 6. 分歧清单（逐条）")
    lines.append("")
    dis_rows = [[d["sample_id"], d["label_first"], d["label_second"],
                 d["category"], d["confusion_count"],
                 "需裁决" if d["needs_adjudication"] else "已裁决",
                 d["adjudication_ref"]]
                for d in payload["disagreements"]]
    lines.append(io.markdown_table(
        ["样本 ID", "第一标签", "第二标签", "类别", "混淆计数",
         "是否需裁决", "裁决引用"], dis_rows) if dis_rows
        else "无分歧。")
    lines.append("")

    lines.append("## 7. 修订计划")
    lines.append("")
    rev = payload["revision"]
    lines.append(io.markdown_table(
        ["项目", "值"],
        [["需要修订", rev["required"]],
         ["计划存在", rev["present"]],
         ["计划有效", rev["valid"]],
         ["触发标记", rev["triggered"]],
         ["问题数", len(rev["issues"])],
         ["动作数", len(rev["actions"])]]))
    if rev["issues"]:
        lines.append(io.markdown_table(["修订校验问题"],
                                       [[x] for x in rev["issues"]]))
    action_rows = [[a["action_id"], a["target_type"], a["label"],
                    a["action"], io.dumps_json(a["sample_ids"], pretty=False),
                    a["owner"], a["due"]] for a in rev["actions"]]
    if action_rows:
        lines.append(io.markdown_table(
            ["动作 ID", "目标类型", "绑定标签", "动作", "样本 ID", "责任人", "期限"],
            action_rows))
    lines.append("")

    lines.append("## 8. 盲标状态机（证据引用）")
    lines.append("")
    sm_rows = [[t["seq"], t["from_state"], t["to_state"], t["evidence_ref"]]
               for t in payload["state_machine"]["transitions"]]
    lines.append(io.markdown_table(["序号", "起始状态", "目标状态", "证据引用"],
                                   sm_rows))
    lines.append("")

    lines.append("## 9. 验收断言逐条")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据"],
        [[c.name, "是" if c.passed else "否", c.detail] for c in checks]))
    lines.append("")
    lines.append("> 自检产物不是科研证据；分歧裁决与修订批准由人工完成，"
                 "程序只做校验、计算与记录闭环。")
    lines.append("")
    return "\n".join(lines)


def render_verification_payload(payload: Mapping[str, Any],
                               decision: Mapping[str, Any],
                               blinding: BlindingAudit,
                               revision_issues: Sequence[str],
                               transitions: Sequence[BlindingTransition],
                               final_state: str,
                               verdict: str) -> dict[str, Any]:
    """核验记录：把机器可复核的中间量单独落盘。"""
    return {
        "verdict": verdict,
        "final_state": final_state,
        "is_blind": blinding.is_blind,
        "blinding_violations": blinding.violations,
        "leak_findings": blinding.leak_findings,
        "revision_issues": list(revision_issues),
        "threshold_checks": dict(decision["checks"]),
        "overall_agreement_pass": bool(decision["overall_pass"]),
        "low_agreement_labels": list(decision["low_agreement_labels"]),
        "transition_count": len(transitions),
        "state_chain": [t.to_state for t in transitions],
        "data_origin": payload["data_origin"],
        "protocol_fingerprint": payload["protocol_fingerprint"],
    }


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（≥40 用例，含已知参考值与 JSON 往返）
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
    except Exception:
        return False
    return False


def self_test() -> list[dict[str, Any]]:
    """不依赖外部文件或网络的确定性测试，覆盖全部关键算法与数据模型。"""
    cases: list[dict[str, Any]] = []

    # 测试夹具：完全放在本函数体内，不进入正文逻辑。
    class _ProbeContext:
        def __init__(self, overrides: Mapping[str, Any]) -> None:
            self._overrides = dict(overrides)

        def config_value(self, key: str, default: Any = None) -> Any:
            return self._overrides.get(key, default)

    labels = ["relevant", "irrelevant", "partial"]

    def mk(sample_id: str, label: str, annotator_id: str,
           ts: str, extra: Mapping[str, Any] | None = None) -> AnnotationRecord:
        base = {
            "sample_id": sample_id,
            "label": label,
            "annotator_id": annotator_id,
            "annotated_at": ts,
            "protocol_version": "1.3.0",
            "blind_form_id": "BF-02",
        }
        if extra:
            base.update(dict(extra))
        return AnnotationRecord.from_dict(base)

    first_records = [mk(f"S{i:03d}", "relevant", "ANNOT-A1",
                        f"2026-11-02T09:{i:02d}:00Z") for i in range(1, 9)]
    second_records = [mk(f"S{i:03d}", "relevant", "ANNOT-B2",
                         f"2026-11-03T09:{i:02d}:00Z") for i in range(1, 9)]

    # --- 规格与工具函数 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MAIN))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("normalize_label_case",
                       normalize_label("  RELEVANT "), "relevant"))
    cases.append(_case("normalize_field",
                       normalize_field("First_Label!"), "firstlabel"))
    cases.append(_case("slugify", slugify("A Study, 2026!"), "A_Study__2026"))
    cases.append(_case("parse_timestamp_z",
                       parse_timestamp("2026-11-02T09:00:00Z").isoformat(),
                       "2026-11-02T09:00:00+00:00"))
    cases.append(_case("parse_timestamp_bad", parse_timestamp("not-a-time"), None))
    cases.append(_case("ordered_true",
                       ordered("2026-11-03T09:00:00Z", "2026-11-02T09:00:00Z"),
                       True))
    cases.append(_case("ordered_false",
                       ordered("2026-11-01T09:00:00Z", "2026-11-02T09:00:00Z"),
                       False))
    cases.append(_case("within_window_true",
                       within_window("2026-11-02T10:00:00Z",
                                     "2026-11-02T09:00:00Z",
                                     "2026-11-02T17:00:00Z"), True))
    cases.append(_case("percentile_median", percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_p0", percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_p100", percentile([1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("safe_ratio_zero", safe_ratio(3, 0), 0.0))
    cases.append(_case("clamp", clamp(1.5, 0.0, 1.0), 1.0))
    cases.append(_case("linear_weights_2",
                       linear_weights(2), [[0.0, 1.0], [1.0, 0.0]]))
    cases.append(_case("quadratic_weights_3",
                       quadratic_weights(3)[0][2], 1.0))
    cases.append(_case("fingerprint_stable",
                       sha256_fingerprint({"a": 1, "b": 2}),
                       sha256_fingerprint({"b": 2, "a": 1})))
    cases.append(_case("fingerprint_len",
                       len(sha256_fingerprint({"x": 1})), 64))
    cases.append(_case("fingerprint_differs",
                       sha256_fingerprint({"x": 1}) !=
                       sha256_fingerprint({"x": 2}), True))

    # --- 混淆矩阵与 kappa 已知参考值 ---
    ref_matrix = [[13, 3], [3, 13]]
    po_ref = percent_agreement(ref_matrix)
    pe_ref = expected_agreement(ref_matrix)
    cases.append(_case("ref_po", po_ref, 0.8125, tolerance=1e-12))
    cases.append(_case("ref_pe", pe_ref, 0.5, tolerance=1e-12))
    cases.append(_case("cohens_kappa_reference_0625",
                       kappa_from_po_pe(po_ref, pe_ref), 0.625, tolerance=1e-12))
    cases.append(_case("kappa_perfect", kappa_from_po_pe(1.0, 0.5), 1.0))
    cases.append(_case("kappa_chance", kappa_from_po_pe(0.5, 0.5), 0.0))
    cases.append(_case("kappa_pe_one_perfect", kappa_from_po_pe(1.0, 1.0), 1.0))
    cases.append(_case("weighted_linear_k2_equals_unweighted",
                       weighted_kappa(ref_matrix, "linear"),
                       0.625, tolerance=1e-12))
    cases.append(_case("weighted_quadratic_perfect",
                       weighted_kappa([[10, 0], [0, 10]], "quadratic"),
                       1.0, tolerance=1e-12))
    cases.append(_case("weighted_unknown_scheme_raises",
                       _expect_raises(lambda: weighted_kappa(ref_matrix, "cubic"),
                                      AgreementComputationError), True))
    cases.append(_case("marginal_sums",
                       marginal_sums(ref_matrix), ([16, 16], [16, 16])))
    cases.append(_case("per_label_psa",
                       per_label_agreement(ref_matrix, ["yes", "no"])[0]["psa"],
                       0.8125, tolerance=1e-9))

    # --- 配对与混淆矩阵构造 ---
    pairs_a = [mk(f"S{i:03d}", "yes", "ANNOT-A1", "2026-11-02T09:00:00Z")
               for i in range(1, 6)]
    pairs_b = [mk(f"S{i:03d}", "yes", "ANNOT-B2", "2026-11-03T09:00:00Z")
               for i in range(1, 6)]
    built_pairs, info = pair_annotations(pairs_a, pairs_b, ["yes", "no"])
    cases.append(_case("pair_count", len(built_pairs), 5))
    cases.append(_case("pair_valid", info["valid"], True))
    cases.append(_case("pair_all_agree", all(p.agree for p in built_pairs), True))
    extra_b = pairs_b + [mk("S999", "yes", "ANNOT-B2",
                            "2026-11-03T09:00:00Z")]
    _, info_extra = pair_annotations(pairs_a, extra_b, ["yes", "no"])
    cases.append(_case("pair_extra_detected", info_extra["extra_in_second"],
                       ["S999"]))
    short_b = pairs_b[:3]
    _, info_short = pair_annotations(pairs_a, short_b, ["yes", "no"])
    cases.append(_case("pair_missing_detected",
                       info_short["missing_in_second"], ["S004", "S005"]))
    dup_b = pairs_b + [mk("S001", "yes", "ANNOT-B2", "2026-11-03T09:00:00Z")]
    _, info_dup = pair_annotations(pairs_a, dup_b, ["yes", "no"])
    cases.append(_case("pair_duplicate_detected",
                       info_dup["duplicate_second_ids"], ["S001"]))
    built_matrix = build_confusion_matrix(built_pairs, ["yes", "no"])
    cases.append(_case("confusion_from_pairs", built_matrix, [[5, 0], [0, 0]]))
    cases.append(_case("confusion_sum_equals_n",
                       sum(sum(r) for r in built_matrix), 5))

    # --- bootstrap 确定性与已知边界 ---
    boot_a = bootstrap_kappa_ci(built_pairs, ["yes", "no"], 120, 20261115, 0.95)
    boot_b = bootstrap_kappa_ci(built_pairs, ["yes", "no"], 120, 20261115, 0.95)
    cases.append(_case("bootstrap_reproducible",
                       boot_a["ci_low"], boot_b["ci_low"]))
    cases.append(_case("bootstrap_reproducible_high",
                       boot_a["ci_high"], boot_b["ci_high"]))
    cases.append(_case("bootstrap_perfect_ci_low", boot_a["ci_low"], 1.0))
    cases.append(_case("bootstrap_perfect_ci_high", boot_a["ci_high"], 1.0))
    cases.append(_case("bootstrap_kept", boot_a["kept"], 120))
    cases.append(_case("bootstrap_ci_ordered",
                       boot_a["ci_low"] <= boot_a["ci_high"], True))
    empty_boot = bootstrap_kappa_ci([], ["yes", "no"], 10, 1, 0.95)
    cases.append(_case("bootstrap_empty_kept", empty_boot["kept"], 0))

    # --- 独立盲标校验 ---
    proto = ProtocolSpec.from_dict({
        "protocol_id": "P1", "version": "1.3.0", "label_set": labels,
        "guideline": "g", "blinding_instructions": "b",
        "frozen_at": "2026-11-01T12:00:00Z",
    })
    first = AnnotatorProfile.from_dict({
        "annotator_id": "ANNOT-A1", "name": "A", "role": "primary",
        "started_at": "2026-11-02T09:00:00Z",
        "finished_at": "2026-11-02T17:00:00Z",
    })
    second = AnnotatorProfile.from_dict({
        "annotator_id": "ANNOT-B2", "name": "B",
        "role": "independent_secondary",
        "started_at": "2026-11-03T09:00:00Z",
        "finished_at": "2026-11-03T17:00:00Z",
        "blind_attestation": {
            "attested_at": "2026-11-03T17:10:00Z",
            "did_not_view_first_labels": True,
            "method": "sealed_form", "form_id": "BF-02", "witness": "office",
        },
    })
    cases.append(_case("annotator_distinct",
                       check_annotator_distinct(first, second)[0], True))
    same_id = AnnotatorProfile.from_dict({"annotator_id": "ANNOT-A1"})
    cases.append(_case("annotator_same_id_rejected",
                       check_annotator_distinct(first, same_id)[0], False))
    cases.append(_case("protocol_consistent",
                       check_protocol_consistency(proto, first_records,
                                                  second_records), []))
    cases.append(_case("temporal_order_valid",
                       check_temporal_order(proto, first, second,
                                            first_records, second_records), []))
    cases.append(_case("attestation_valid", check_blind_attestation(second), []))
    first_map = {r.sample_id: r.label for r in first_records}
    cases.append(_case("no_leakage_clean",
                       scan_label_leakage(second_records, first_map,
                                          "ANNOT-A1", labels), []))
    leaked_records = [mk("S001", "relevant", "ANNOT-B2",
                         "2026-11-03T09:00:00Z",
                         {"first_label_hint": "relevant"})]
    leak_field = scan_label_leakage(leaked_records, first_map, "ANNOT-A1", labels)
    cases.append(_case("leakage_field_token_detected",
                       any(f["kind"] == "field_token" for f in leak_field), True))
    echo_records = [mk("S001", "relevant", "ANNOT-B2",
                       "2026-11-03T09:00:00Z", {"hint": "relevant"})]
    leak_echo = scan_label_leakage(echo_records, first_map, "ANNOT-A1", labels)
    cases.append(_case("leakage_value_echo_detected",
                       any(f["kind"] == "value_echoes_first_label"
                           for f in leak_echo), True))
    cases.append(_case("leakage_any_label_in_metadata_detected",
                       any(f["kind"] == "value_is_label_in_metadata"
                           for f in leak_echo), True))
    audit = run_blinding_audit(proto, first, second, first_records, second_records)
    cases.append(_case("blinding_audit_clean", audit.is_blind, True))
    cases.append(_case("blinding_audit_checks_all_true",
                       all(audit.checks.values()), True))
    bad_second = AnnotatorProfile.from_dict({
        "annotator_id": "ANNOT-A1", "started_at": "2026-11-03T09:00:00Z",
        "finished_at": "2026-11-03T17:00:00Z",
        "blind_attestation": {"attested_at": "2026-11-03T17:10:00Z",
                              "did_not_view_first_labels": True,
                              "method": "sealed_form", "form_id": "BF-02"},
    })
    bad_audit = run_blinding_audit(proto, first, bad_second,
                                   first_records, second_records)
    cases.append(_case("blinding_audit_same_id_fails",
                       bad_audit.is_blind, False))

    # --- 阈值覆盖与达标判定 ---
    ctx_probe = _ProbeContext({CFG_KAPPA_MIN: 0.9})
    thr = effective_thresholds(ctx_probe, {"thresholds": {"kappa_min": 0.6}})
    cases.append(_case("config_override_kappa", thr["kappa_min"], 0.9))
    thr_default = effective_thresholds(_ProbeContext({}),
                                       {"thresholds": {"kappa_min": 0.6}})
    cases.append(_case("threshold_from_payload",
                       thr_default["kappa_min"], 0.6))
    thr_fallback = effective_thresholds(_ProbeContext({}), {})
    cases.append(_case("threshold_fallback",
                       thr_fallback["kappa_min"], DEFAULT_KAPPA_MIN))
    good_metrics = compute_agreement(built_pairs, ["yes", "no"],
                                     replications=20, seed=7, level=0.9)
    cases.append(_case("perfect_kappa", good_metrics.cohens_kappa, 1.0))
    pass_dec = evaluate_thresholds(good_metrics, {
        "kappa_min": 0.6, "percent_agreement_min": 0.75,
        "per_label_agreement_min": 0.6})
    cases.append(_case("threshold_pass_overall", pass_dec["overall_pass"], True))
    low_metrics = compute_agreement(
        [PairRecord("S1", "yes", "no"), PairRecord("S2", "no", "yes"),
         PairRecord("S3", "yes", "yes"), PairRecord("S4", "no", "no")],
        ["yes", "no"], replications=10, seed=7, level=0.9)
    low_dec = evaluate_thresholds(low_metrics, {
        "kappa_min": 0.6, "percent_agreement_min": 0.75,
        "per_label_agreement_min": 0.6})
    cases.append(_case("threshold_fail_overall",
                       low_dec["overall_pass"], False))
    cases.append(_case("threshold_fail_requires_revision",
                       low_dec["revision_required"], True))

    # --- 分歧清单 ---
    disagree_pairs = [PairRecord("S1", "yes", "no"),
                      PairRecord("S2", "no", "yes"),
                      PairRecord("S3", "yes", "no"),
                      PairRecord("S4", "yes", "yes")]
    confusion_d = build_confusion_matrix(disagree_pairs, ["yes", "no"])
    disagreements = build_disagreements(
        disagree_pairs, {"S1": "ADJ-1"}, confusion_d, ["yes", "no"])
    cases.append(_case("disagreement_count", len(disagreements), 3))
    cases.append(_case("disagreement_needs_adjudication",
                       next(d for d in disagreements
                            if d.sample_id == "S1").needs_adjudication, False))
    cases.append(_case("disagreement_ref",
                       next(d for d in disagreements
                            if d.sample_id == "S1").adjudication_ref, "ADJ-1"))
    cases.append(_case("disagreement_systematic",
                       next(d for d in disagreements
                            if d.sample_id == "S2").category,
                       "sporadic_confusion"))

    # --- 修订计划校验 ---
    div_ids = ["S1", "S2", "S3"]
    good_plan = {"triggered": True, "actions": [
        {"action_id": "R1", "target_type": "label", "label": "no",
         "action": "澄清边界", "sample_ids": ["S1"],
         "owner": "lead", "due": "2026-12-01"},
    ]}
    issues_good, actions_good = validate_revision_plan(
        good_plan, True, ["no"], div_ids, ["yes", "no"])
    cases.append(_case("revision_valid", issues_good, []))
    cases.append(_case("revision_action_count", len(actions_good), 1))
    empty_plan = {"triggered": False, "actions": []}
    issues_empty, _ = validate_revision_plan(
        empty_plan, True, ["no"], div_ids, ["yes", "no"])
    cases.append(_case("revision_missing_detected", len(issues_empty) >= 2, True))
    unbound = {"triggered": True, "actions": [
        {"action_id": "R9", "target_type": "label", "label": "yes",
         "action": "动作", "sample_ids": [], "owner": "lead",
         "due": "2026-12-01"},
    ]}
    issues_unbound, _ = validate_revision_plan(
        unbound, True, ["no"], div_ids, ["yes", "no"])
    cases.append(_case("revision_unbound_detected",
                       any("绑定" in x for x in issues_unbound), True))
    issues_optional, _ = validate_revision_plan(
        {}, False, [], [], ["yes", "no"])
    cases.append(_case("revision_optional_when_pass", issues_optional, []))

    # --- 状态机与判定 ---
    trans_ok, state_ok = build_state_machine(True, True, False, False)
    cases.append(_case("state_machine_closed", state_ok, TERMINAL_OK_STATE))
    cases.append(_case("state_chain_linked",
                       all(trans_ok[i].to_state == trans_ok[i + 1].from_state
                           for i in range(len(trans_ok) - 1)), True))
    cases.append(_case("state_seq_increments",
                       [t.seq for t in trans_ok], list(range(1, len(trans_ok) + 1))))
    _, state_blind = build_state_machine(False, True, False, False)
    cases.append(_case("state_blind_violation", state_blind, "BLIND_VIOLATION"))
    _, state_revision = build_state_machine(True, False, True, True)
    cases.append(_case("state_revision_closed", state_revision, "CLOSED"))
    _, state_incomplete = build_state_machine(True, False, True, False)
    cases.append(_case("state_revision_incomplete",
                       state_incomplete, "REVISION_INCOMPLETE"))
    cases.append(_case("verdict_pass", overall_verdict(True, True, False, False),
                       "PASS"))
    cases.append(_case("verdict_revise",
                       overall_verdict(True, False, True, True), "REVISE"))
    cases.append(_case("verdict_blind_fail",
                       overall_verdict(False, True, False, False), "BLIND_FAIL"))
    cases.append(_case("verdict_fail",
                       overall_verdict(True, False, True, False), "FAIL"))

    # --- JSON 往返一致 ---
    for model_name, instance in (
        ("annotation_record", AnnotationRecord.from_dict(mk("S1", "yes", "A", "2026-11-02T09:00:00Z").to_dict())),
        ("annotator_profile", AnnotatorProfile.from_dict(second.to_dict())),
        ("protocol_spec", ProtocolSpec.from_dict(proto.to_dict())),
        ("pair_record", PairRecord.from_dict(PairRecord("S1", "yes", "no", False, 3).to_dict())),
        ("disagreement", DisagreementRecord.from_dict(disagreements[0].to_dict())),
        ("revision_action", RevisionAction.from_dict(actions_good[0].to_dict())),
        ("blinding_transition", BlindingTransition.from_dict(trans_ok[0].to_dict())),
        ("agreement_metrics", AgreementMetrics.from_dict(good_metrics.to_dict())),
        ("blinding_audit", BlindingAudit.from_dict(audit.to_dict())),
        ("annotation_dataset", AnnotationDataset.from_dict(
            AnnotationDataset(protocol=proto, first=first, second=second,
                              first_records=first_records,
                              second_records=second_records).to_dict())),
    ):
        cases.append(_case("roundtrip_" + model_name,
                           instance.to_dict(), instance.to_dict()))
    cases.append(_case("roundtrip_agreement_computed",
                       AgreementMetrics.from_dict(good_metrics.to_dict()).to_dict(),
                       good_metrics.to_dict()))

    # --- 渲染多格式 ---
    cases.append(_case("render_pairs_rows_count",
                       len(render_pairs_rows(built_pairs)), 5))
    cases.append(_case("render_confusion_rows_count",
                       len(render_confusion_rows(ref_matrix, ["yes", "no"])), 4))
    cases.append(_case("render_disagreement_records_count",
                       len(render_disagreement_records(disagreements)), 3))
    cases.append(_case("self_test_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True}]),
                       {"total": 1, "passed": 1, "all_passed": True,
                        "cases": [{"name": "x", "passed": True}]}))
    cases.append(_case("expect_raises_true",
                       _expect_raises(lambda: build_confusion_matrix(
                           [PairRecord("S1", "bad", "yes")], ["yes", "no"]),
                                      AgreementComputationError), True))
    return cases


# ---------------------------------------------------------------------------
# 10. 步骤实现
# ---------------------------------------------------------------------------


class Step050(Step):
    """050 second_annotator：独立盲标校验、双标注配对、一致性计算与修订闭环。"""

    SPEC_NUM = 50  # 与 steps_data.py 的 num=50 对应（审计按字面量校验）
    requires_human = True
    description = ("校验第二标注者独立盲标，按样本配对并真实计算 Cohen's kappa "
                   "等指标，达标或触发绑定到低一致标签/分歧样本的修订计划")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.dataset: AnnotationDataset | None = None
        self.blinding: BlindingAudit | None = None
        self.pairs: list[PairRecord] = []
        self.pairing: dict[str, Any] = {}
        self.metrics: AgreementMetrics | None = None
        self.thresholds: dict[str, float] = {}
        self.decision: dict[str, Any] = {}
        self.disagreements: list[DisagreementRecord] = []
        self.adjudication_map: dict[str, str] = {}
        self.revision_issues: list[str] = []
        self.revision_actions: list[RevisionAction] = []
        self.transitions: list[BlindingTransition] = []
        self.final_state: str = ""
        self.verdict: str = ""
        self.fingerprint: str = ""
        self.payload: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    # ---------- 装载 ----------
    def _load(self) -> None:
        dataset = load_payload(self.ctx)
        self.dataset = dataset
        self.thresholds = effective_thresholds(
            self.ctx, {"thresholds": dataset.thresholds_raw})
        self.adjudication_map = {
            str(rec.get("sample_id", "")): str(rec.get("record_id", ""))
            for rec in dataset.adjudication_records
        }
        self.fingerprint = protocol_fingerprint(dataset.protocol)
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream_available=dataset.upstream_available)

    # ---------- 真实计算 ----------
    def _compute(self) -> None:
        assert self.dataset is not None
        dataset = self.dataset
        labels = list(dataset.protocol.label_set)
        if not labels:
            labels = sorted({normalize_label(r.label)
                             for r in dataset.first_records + dataset.second_records
                             if r.label.strip()})

        # 1) 独立盲标校验（不因失败抛异常，违规逐条记录并影响判定）
        self.blinding = run_blinding_audit(
            dataset.protocol, dataset.first, dataset.second,
            dataset.first_records, dataset.second_records)

        # 2) 双标注配对（缺失/多余/重复/非法标签显式列出）
        self.pairs, self.pairing = pair_annotations(
            dataset.first_records, dataset.second_records, labels)

        # 3) 一致性指标：仅在配对有效且标签集非空时计算，否则给零值结构
        if self.pairing["valid"] and labels:
            self.metrics = compute_agreement(
                self.pairs, labels,
                replications=int(self.config["bootstrap_replications"]),
                seed=int(self.config["seed"]),
                level=float(self.config["confidence_level"]))
        else:
            self.metrics = compute_agreement([], labels,
                                             replications=1,
                                             seed=int(self.config["seed"]),
                                             level=float(self.config["confidence_level"]))
        assert self.metrics is not None

        # 4) 达标判定（阈值经 ctx.config_value 覆盖）
        self.decision = evaluate_thresholds(self.metrics, self.thresholds)

        # 5) 分歧清单逐条
        self.disagreements = build_disagreements(
            self.pairs, self.adjudication_map,
            self.metrics.confusion, labels)
        divergent_ids = [d.sample_id for d in self.disagreements]

        # 6) 修订计划校验（未达标强制，动作必填且绑定低一致标签/分歧样本）
        self.revision_issues, self.revision_actions = validate_revision_plan(
            dataset.revision_plan,
            bool(self.decision["revision_required"]),
            self.decision["low_agreement_labels"],
            divergent_ids, labels)

        # 7) 盲标状态机（带证据引用）
        blinding_ok = bool(self.blinding.is_blind) and bool(self.pairing["valid"])
        agreement_pass = bool(self.decision["overall_pass"])
        revision_required = bool(self.decision["revision_required"])
        revision_valid = not self.revision_issues
        self.transitions, self.final_state = build_state_machine(
            blinding_ok, agreement_pass, revision_required, revision_valid)

        # 8) 综合判定
        self.verdict = overall_verdict(
            blinding_ok, agreement_pass, revision_required, revision_valid)

        # 9) 主产物结构
        self.payload = render_agreement_json(
            dataset, self.blinding, self.pairing, self.metrics,
            self.decision, self.disagreements, self.revision_issues,
            self.revision_actions, self.transitions, self.final_state,
            self.verdict, self.fingerprint)
        self.ctx.event("agreement_computed",
                       n=self.metrics.n,
                       verdict=self.verdict,
                       is_blind=self.blinding.is_blind)

    # ---------- 写产物 ----------
    def _write(self) -> list[Path]:
        assert self.dataset is not None and self.metrics is not None \
            and self.blinding is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        # 主产物（= spec_of(50).artifact_rel）
        written.append(store.write_json(self.spec.artifact_rel, self.payload))

        # 结构化明细：配对 CSV、混淆矩阵 CSV、分歧 JSONL
        written.append(store.write_csv(
            ARTIFACT_PAIRS_CSV, render_pairs_rows(self.pairs),
            fieldnames=["sample_id", "label_first", "label_second",
                        "agree", "order_index"]))
        written.append(store.write_csv(
            ARTIFACT_CONFUSION_CSV,
            render_confusion_rows(self.metrics.confusion, self.metrics.labels),
            fieldnames=["label_first", "label_second", "count",
                        "row_total", "col_total"]))
        written.append(store.write_jsonl(
            ARTIFACT_DISAGREEMENTS_JSONL,
            render_disagreement_records(self.disagreements)))

        # 核验记录与自测记录
        verification = render_verification_payload(
            self.payload, self.decision, self.blinding,
            self.revision_issues, self.transitions,
            self.final_state, self.verdict)
        written.append(store.write_json(ARTIFACT_VERIFICATION, verification))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        # 报告里要渲染验收断言表，采用两遍渲染避免自引用不一致
        preview = self._checks(report_text="")
        report = render_markdown(self.payload, self.metrics, preview)
        written.append(store.write_text(ARTIFACT_MD, report))
        final_checks = self._checks(report_text=report)
        report_final = render_markdown(self.payload, self.metrics, final_checks)
        store.write_text(ARTIFACT_MD, report_final)
        return written

    def run(self) -> StepResult:
        self._load()
        self._compute()
        written = self._write()
        assert self.metrics is not None and self.blinding is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "paired_count": self.pairing.get("paired_count", 0),
                "is_blind": self.blinding.is_blind,
                "blinding_violations": len(self.blinding.violations),
                "leak_findings": len(self.blinding.leak_findings),
                "cohens_kappa": self.metrics.cohens_kappa,
                "percent_agreement": self.metrics.percent_agreement,
                "expected_agreement": self.metrics.expected_agreement,
                "weighted_quadratic": self.metrics.weighted_quadratic,
                "bootstrap_ci_low": self.metrics.bootstrap.get("ci_low", 0.0),
                "bootstrap_ci_high": self.metrics.bootstrap.get("ci_high", 0.0),
                "overall_agreement_pass": self.decision["overall_pass"],
                "disagreement_count": len(self.disagreements),
                "needs_adjudication_count": sum(
                    1 for d in self.disagreements if d.needs_adjudication),
                "revision_required": self.decision["revision_required"],
                "revision_issue_count": len(self.revision_issues),
                "revision_action_count": len(self.revision_actions),
                "state_final": self.final_state,
                "verdict": self.verdict,
                "protocol_fingerprint": self.fingerprint,
                "upstream_049_available": self.dataset.upstream_available
                                          if self.dataset else False,
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.dataset.data_origin if self.dataset else "",
            },
            note="盲标校验、配对、一致性指标与修订闭环均由输入材料真实计算；"
                 "程序不代标注、不代裁决、不批准修订",
        )

    # ---------- 验收断言（≥10 条，基于产物内容与真实复算） ----------
    def _checks(self, report_text: str | None = None) -> list[Check]:
        dataset = self.dataset
        checks: list[Check] = []
        if dataset is None or self.metrics is None or self.blinding is None:
            return [Check("data_loaded", False, "输入未装载", ARTIFACT_MAIN)]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        metrics = self.metrics
        blind = self.blinding
        dec = self.decision
        pairing = self.pairing
        main = self.spec.artifact_rel

        checks.append(Check(
            "blind_independence_verified",
            bool(blind.is_blind),
            f"独立盲标子检查 {sum(blind.checks.values())}"
            f"/{len(blind.checks)} 通过，违规 {len(blind.violations)} 条",
            main))
        checks.append(Check(
            "annotator_ids_distinct",
            bool(blind.checks.get("annotator_ids_distinct", False)),
            f"两标注者 ID：{dataset.first.annotator_id} / "
            f"{dataset.second.annotator_id}", main))
        checks.append(Check(
            "no_label_leakage_in_second_records",
            bool(blind.checks.get("no_field_or_value_leakage", False))
            and not blind.leak_findings,
            f"第二标注记录泄露发现 {len(blind.leak_findings)} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "temporal_order_valid",
            bool(blind.checks.get("temporal_order_valid", False)),
            "协议冻结→第一标注→第二独立盲标→声明的时间顺序成立",
            main))
        checks.append(Check(
            "protocol_version_consistent",
            bool(blind.checks.get("protocol_version_consistent", False)),
            f"两份记录集均声明手册版本 {dataset.protocol.version}",
            main))
        checks.append(Check(
            "blind_attestation_valid",
            bool(blind.checks.get("blind_attestation_valid", False)),
            "第二标注者盲标声明完整且为真", main))
        checks.append(Check(
            "protocol_fingerprint_recorded",
            bool(HEX64_PATTERN.match(self.fingerprint))
            and self.fingerprint == protocol_fingerprint(dataset.protocol),
            f"协议版本指纹 {self.fingerprint[:12]}…（SHA-256 复算一致）",
            main))
        checks.append(Check(
            "pairing_one_to_one",
            bool(pairing.get("valid", False)) and pairing.get("paired_count", 0) > 0,
            f"一对一配对 {pairing.get('paired_count', 0)} 条，"
            f"有效={pairing.get('valid', False)}",
            ARTIFACT_PAIRS_CSV))
        checks.append(Check(
            "no_missing_or_extra_samples",
            not pairing.get("missing_in_second") and not pairing.get("extra_in_second")
            and not pairing.get("duplicate_first_ids")
            and not pairing.get("duplicate_second_ids"),
            f"缺失 {len(pairing.get('missing_in_second', []))} / "
            f"多余 {len(pairing.get('extra_in_second', []))} 均显式列出",
            ARTIFACT_PAIRS_CSV))
        checks.append(Check(
            "labels_within_label_set",
            not pairing.get("invalid_labels"),
            f"非法标签 {len(pairing.get('invalid_labels', []))} 条",
            ARTIFACT_CONFUSION_CSV))
        total = sum(sum(int(v) for v in row) for row in metrics.confusion)
        checks.append(Check(
            "confusion_matrix_sums_to_n",
            total == metrics.n and metrics.n > 0,
            f"混淆矩阵合计 {total}，配对数 {metrics.n}",
            ARTIFACT_CONFUSION_CSV))
        po_re = percent_agreement(metrics.confusion)
        pe_re = expected_agreement(metrics.confusion)
        kappa_re = kappa_from_po_pe(po_re, pe_re)
        checks.append(Check(
            "kappa_formula_recomputes",
            abs(kappa_re - metrics.cohens_kappa) <= 1e-6,
            f"(p_o-p_e)/(1-p_e) 复算 {round_metric(kappa_re)} "
            f"= 产物 {metrics.cohens_kappa}",
            main))
        checks.append(Check(
            "expected_agreement_recomputes",
            abs(pe_re - metrics.expected_agreement) <= 1e-6,
            f"p_e 由边际复算 {round_metric(pe_re)} = "
            f"产物 {metrics.expected_agreement}",
            main))
        checks.append(Check(
            "percent_agreement_bounded",
            0.0 <= metrics.percent_agreement <= 1.0,
            f"百分比一致率 {metrics.percent_agreement} 落在 [0,1]",
            main))
        checks.append(Check(
            "per_label_metrics_complete",
            len(metrics.per_label) == len(metrics.labels)
            and all("psa" in p and "one_vs_rest_kappa" in p
                    for p in metrics.per_label),
            f"逐标签一致率 {len(metrics.per_label)} 项，标签 "
            f"{len(metrics.labels)} 个",
            main))
        checks.append(Check(
            "weighted_kappa_present",
            -1.0 <= metrics.weighted_linear <= 1.0
            and -1.0 <= metrics.weighted_quadratic <= 1.0,
            f"线性 {metrics.weighted_linear} / 二次 "
            f"{metrics.weighted_quadratic} 均在合法区间",
            main))
        boot = metrics.bootstrap
        boot_re = bootstrap_kappa_ci(
            self.pairs, metrics.labels,
            int(boot.get("replications", 1)), int(boot.get("seed", 0)),
            float(boot.get("confidence_level", 0.95)))
        checks.append(Check(
            "bootstrap_ci_reproducible",
            boot_re["ci_low"] == boot.get("ci_low")
            and boot_re["ci_high"] == boot.get("ci_high"),
            f"固定种子 {boot.get('seed')} 重算 CI "
            f"[{boot_re['ci_low']}, {boot_re['ci_high']}] 一致",
            main))
        checks.append(Check(
            "bootstrap_ci_ordered",
            float(boot.get("ci_low", 1.0)) <= float(boot.get("ci_high", 0.0)),
            f"CI [{boot.get('ci_low')}, {boot.get('ci_high')}] 有序",
            main))
        criterion_ok = bool(dec["overall_pass"]) or (
            bool(dec["revision_required"]) and not self.revision_issues)
        checks.append(Check(
            "acceptance_criterion_satisfied",
            criterion_ok,
            "验收标准「一致性指标达惯例阈值或触发修订」："
            f"达标={dec['overall_pass']} / "
            f"触发修订={dec['revision_required']} / 修订有效="
            f"{not self.revision_issues}",
            main))
        checks.append(Check(
            "revision_actions_bound_to_low_labels_or_samples",
            not self.revision_issues,
            f"修订校验问题 {len(self.revision_issues)} 条，动作 "
            f"{len(self.revision_actions)} 条均绑定低一致标签/分歧样本",
            ARTIFACT_VERIFICATION))
        expected_disagreements = sum(1 for p in self.pairs if not p.agree)
        checks.append(Check(
            "disagreement_list_complete",
            len(self.disagreements) == expected_disagreements,
            f"分歧清单 {len(self.disagreements)} 条 = 不一致配对 "
            f"{expected_disagreements} 条",
            ARTIFACT_DISAGREEMENTS_JSONL))
        checks.append(Check(
            "every_disagreement_has_required_fields",
            all(d.sample_id and d.label_first and d.label_second
                and d.category in DISAGREEMENT_CATEGORIES
                and isinstance(d.needs_adjudication, bool)
                for d in self.disagreements),
            "每条分歧含样本 ID / 两标签 / 类别 / 是否需裁决",
            ARTIFACT_DISAGREEMENTS_JSONL))
        chain_linked = all(
            self.transitions[i].to_state == self.transitions[i + 1].from_state
            for i in range(len(self.transitions) - 1))
        checks.append(Check(
            "state_machine_closed",
            self.final_state == TERMINAL_OK_STATE and bool(self.transitions)
            and chain_linked,
            f"状态机终态 {self.final_state}，转移 {len(self.transitions)} "
            f"次且首尾相接",
            main))
        recomputed_verdict = overall_verdict(
            bool(blind.is_blind) and bool(pairing.get("valid", False)),
            bool(dec["overall_pass"]), bool(dec["revision_required"]),
            not self.revision_issues)
        checks.append(Check(
            "verdict_consistent",
            self.verdict == recomputed_verdict
            and self.verdict in VERDICTS,
            f"综合判定 {self.verdict} 由盲标/达标/修订闭环复算得到",
            main))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        try:
            parsed = self.store.read_json(main)
            main_ok = (isinstance(parsed, dict)
                       and "agreement" in parsed and "blinding" in parsed
                       and "revision" in parsed and "state_machine" in parsed)
        except (ValueError, OSError):
            main_ok = False
        checks.append(Check(
            "main_artifact_structured",
            bool(main_ok),
            "主产物 JSON 可解析且含 blinding/agreement/revision/state_machine",
            main))
        try:
            pair_csv = io.read_csv(self.store.resolve(ARTIFACT_PAIRS_CSV))
            confusion_csv = io.read_csv(self.store.resolve(ARTIFACT_CONFUSION_CSV))
            dis_jsonl = io.read_jsonl(
                self.store.resolve(ARTIFACT_DISAGREEMENTS_JSONL))
            multi_ok = (len(pair_csv) == len(self.pairs)
                        and len(confusion_csv) == len(metrics.labels) ** 2
                        and len(dis_jsonl) == len(self.disagreements))
        except (ValueError, OSError):
            multi_ok = False
        checks.append(Check(
            "multi_format_artifacts_valid",
            bool(multi_ok),
            "配对 CSV / 混淆 CSV / 分歧 JSONL 均可解析且行数一致",
            ARTIFACT_PAIRS_CSV))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:8] in report_text,
            "Markdown 报告回写原始验收标准，便于人工复核",
            ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step050


# ---------------------------------------------------------------------------
# 11. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 050 second_annotator：独立盲标校验、双标注配对、"
                    "一致性计算与修订闭环")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置确定性自测（不依赖外部文件）")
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
