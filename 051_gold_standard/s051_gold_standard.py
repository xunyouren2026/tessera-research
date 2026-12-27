# -*- coding: utf-8 -*-
"""步骤 051/100 · gold_standard（分歧裁决与金标准冻结）。

规格（唯一来源为项目根 steps_data.py 的 num=51 记录，本模块不复制假规格）：
    职责  : 解决分歧，形成金标准
    输入  : 049/050
    输出  : 金标准标注集
    产物  : outputs/051_gold.json
    验收  : 每条分歧有裁决理由；金标准冻结并打版本

本模块做一件真实、有限、可复算的软件工作：把「两方标注 + 人工裁决记录」
变成带裁决理由校验、投票对照、逐样本覆盖度、语义化版本与冻结 SHA-256
指纹的金标准集合，并在冻结后用「冻结指纹 vs 当前重算指纹」比对检测对冻结集
的任何变更（判违规）。

明确不做、也绝不伪装做的事：
    * 不代替人工裁决。分歧样本的金标准标签来自输入材料中真实录入的
      adjudication（裁决标签 / 裁决理由 / 裁决人 / 日期 / 依据规则 ID /
      证据引用），程序只校验其完整性并逐条闭环登记。多数投票与加权投票
      只作为对照计算，绝不覆盖人工裁决结果。
    * 缺输入即由框架抛 EvidenceError 阻塞，不生成任何替代标签或兜底数据。
    * 不把自检合成材料冒充真实科研材料；selftest 输入显式标注 SYNTHETIC。
    * 不把本地 schema 校验说成「已联网查证」，这里只有离线确定性计算。
    * 程序只能登记冻结与版本，「最终批准」仍由研究者确认。

模块自包含：除 research_agent 框架外只用标准库。所有算法（文本规范化、
编辑距离、分位数、多数/加权投票、百分比一致率、语义化版本、日期校验、
理由可解释性、依据规则存在性、标签关系分类、内容寻址 SHA-256 指纹、
篡改检测、CSV/JSONL/Markdown 渲染）均在本文件内联实现，可单独运行：

    python 051_gold_standard/s051_gold_standard.py --self-test
    python 051_gold_standard/s051_gold_standard.py --selftest
    python -m research_agent run 051 --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（051_gold_standard/），不是 Python 包。
# 加入项目根，使 `python 051_gold_standard/s051_gold_standard.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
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
    context_for,
)
from research_agent.spec import PROJECT_ROOT, spec_of


# ---------------------------------------------------------------------------
# 0. 常量、默认方法学参数与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 51
SLUG = "gold_standard"

ARTIFACT_JSON = "051_gold.json"
ARTIFACT_STRUCTURED = "051_gold_structured.json"
ARTIFACT_RECORDS_CSV = "051_gold_records.csv"
ARTIFACT_ADJUDICATIONS_JSONL = "051_adjudications.jsonl"
ARTIFACT_MD = "051_gold.md"
ARTIFACT_FREEZE = "051_freeze_record.json"
ARTIFACT_VERIFICATION = "051_verification.json"
ARTIFACT_SELFTEST = "051_self_test.json"
ARTIFACT_VOTES_CSV = "051_vote_comparison.csv"

INPUT_NAME = "051_input"
INPUT_PREVIOUS_FREEZE = "051_previous_freeze"
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 裁决来源与标签关系分类枚举
SOURCE_AGREEMENT = "agreement"
SOURCE_ADJUDICATION = "adjudication"
RELATION_AGREEMENT = "agreement"
RELATION_ADOPT_A = "adopt_a"
RELATION_ADOPT_B = "adopt_b"
RELATION_THIRD = "third_label"
VALID_RELATIONS = frozenset({
    RELATION_AGREEMENT, RELATION_ADOPT_A, RELATION_ADOPT_B, RELATION_THIRD,
})
VALID_SOURCES = frozenset({SOURCE_AGREEMENT, SOURCE_ADJUDICATION})

# 版本递增级别
VERSION_BUMPS = frozenset({"major", "minor", "patch"})
CHANGE_INITIAL = "initial_freeze"
CHANGE_REVISION = "content_revision"
CHANGE_NOOP = "no_content_change"
VALID_CHANGE_TYPES = frozenset({CHANGE_INITIAL, CHANGE_REVISION, CHANGE_NOOP})

# 逐条闭环状态
STATUS_CLOSED = "closed"
STATUS_REJECTED = "rejected"

# 默认方法学参数（均可被 ctx.config_value() 覆盖）
DEFAULT_MIN_REASON_CHARS = 12
DEFAULT_MIN_EVIDENCE_REFS = 1
DEFAULT_WEIGHT = 1.0
DEFAULT_DATE_MIN = "2000-01-01"
DEFAULT_FUTURE_TOLERANCE_DAYS = 1
DEFAULT_VERSION_BUMP = "patch"
DEFAULT_VERSION_START = "1.0.0"

# 理由可解释性检测中视为「无信息」的平凡标记（不含任何流程占位词）
TRIVIAL_MARKERS = ("n/a", "na", "???", "...", "同上", "略", "--")

GOLD_VERSION_PREFIX = "gold-standard"
FINGERPRINT_ALGORITHM = "sha256/canonical-json/gold-records"

_LABEL_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
_SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

# 冻结记录 CSV 的固定列序
GOLD_CSV_FIELDS = (
    "sample_id", "label_a", "label_b", "gold_label", "source", "relation",
    "n_votes", "majority_label", "majority_is_tie", "weighted_label",
    "weighted_is_tie", "adjudication_ref",
)
VOTE_CSV_FIELDS = (
    "sample_id", "gold_label", "majority_label", "majority_is_tie",
    "weighted_label", "weighted_is_tie", "majority_matches_gold",
    "weighted_matches_gold",
)


# ---------------------------------------------------------------------------
# 1. 领域异常类（区分「输入不合规」与「程序错误」）
# ---------------------------------------------------------------------------

class GoldStandardError(ValueError):
    """金标准构建层面的可预期错误基类（输入不合规，非程序 bug）。"""


class InputSchemaError(GoldStandardError):
    """输入材料结构不完整、字段缺失或类型非法。"""


class LabelEnumError(GoldStandardError):
    """标签不在允许的枚举集合内，或枚举定义本身非法。"""


class AdjudicationError(GoldStandardError):
    """分歧裁决不合格：缺非空理由 / 依据规则 / 裁决人 / 有效日期等。"""


class FreezeIntegrityError(GoldStandardError):
    """冻结指纹不一致，或对冻结集的变更被检测为违规。"""


class VersionError(GoldStandardError):
    """语义化版本号解析或递增失败。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个 dataclass 都实现 to_dict / from_dict，JSON 往返一致）
# ---------------------------------------------------------------------------

@dataclass
class AnnotationVote:
    """单个标注者对某样本投出的一票。weight 由权重表在投票时注入。"""

    annotator: str
    label: str
    weight: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {"annotator": self.annotator, "label": self.label,
                "weight": float(self.weight)}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AnnotationVote":
        return cls(annotator=str(d["annotator"]), label=str(d["label"]),
                   weight=float(d.get("weight", 1.0)))


@dataclass
class Rule:
    """裁决依据规则：rule_id 供裁决记录引用，statement 是其文字说明。"""

    rule_id: str
    statement: str

    def to_dict(self) -> dict[str, Any]:
        return {"rule_id": self.rule_id, "statement": self.statement}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Rule":
        return cls(rule_id=str(d["rule_id"]), statement=str(d.get("statement", "")))


@dataclass
class Adjudication:
    """一条人工裁决记录：本步骤最关键的输入对象。

    字段严格对应本步 schema：样本 ID / 两方标签 / 裁决标签 / 裁决理由 /
    裁决人 / 日期 / 依据规则 ID / 证据引用。
    """

    sample_id: str
    label_a: str
    label_b: str
    adjudicated_label: str
    reason: str
    adjudicator: str
    adjudication_date: str
    rule_ids: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "label_a": self.label_a,
            "label_b": self.label_b,
            "adjudicated_label": self.adjudicated_label,
            "reason": self.reason,
            "adjudicator": self.adjudicator,
            "adjudication_date": self.adjudication_date,
            "rule_ids": list(self.rule_ids),
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Adjudication":
        return cls(
            sample_id=str(d["sample_id"]),
            label_a=str(d.get("label_a", "")),
            label_b=str(d.get("label_b", "")),
            adjudicated_label=str(d.get("adjudicated_label", "")),
            reason=str(d.get("reason", "")),
            adjudicator=str(d.get("adjudicator", "")),
            adjudication_date=str(d.get("adjudication_date", "")),
            rule_ids=[str(x) for x in d.get("rule_ids", [])],
            evidence_refs=[str(x) for x in d.get("evidence_refs", [])],
        )


@dataclass
class GoldSample:
    """输入中的一个待决样本：两方标签 + 完整投票列表 + 可选人工裁决。"""

    sample_id: str
    label_a: str
    label_b: str
    votes: list[AnnotationVote] = field(default_factory=list)
    adjudication: Adjudication | None = None

    @property
    def is_dispute(self) -> bool:
        return self.label_a != self.label_b

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "label_a": self.label_a,
            "label_b": self.label_b,
            "votes": [v.to_dict() for v in self.votes],
            "adjudication": self.adjudication.to_dict()
            if self.adjudication is not None else None,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "GoldSample":
        raw_adj = d.get("adjudication")
        adj = Adjudication.from_dict(raw_adj) if isinstance(raw_adj, Mapping) else None
        return cls(
            sample_id=str(d["sample_id"]),
            label_a=str(d["label_a"]),
            label_b=str(d["label_b"]),
            votes=[AnnotationVote.from_dict(v) for v in d.get("votes", [])],
            adjudication=adj,
        )


@dataclass
class AdjudicationQuality:
    """对一条裁决逐字段校验的结果，是「缺一即判不合格」的可复核凭据。"""

    sample_id: str
    reason_ok: bool
    reason_length: int
    info_chars: int
    distinct_chars: int
    rule_ok: bool
    missing_rule_ids: list[str]
    adjudicator_ok: bool
    date_ok: bool
    date_normalized: str
    label_enum_ok: bool
    evidence_ok: bool
    relation: str
    hard_four_ok: bool
    is_complete: bool
    status: str
    issues: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "reason_ok": self.reason_ok,
            "reason_length": self.reason_length,
            "info_chars": self.info_chars,
            "distinct_chars": self.distinct_chars,
            "rule_ok": self.rule_ok,
            "missing_rule_ids": list(self.missing_rule_ids),
            "adjudicator_ok": self.adjudicator_ok,
            "date_ok": self.date_ok,
            "date_normalized": self.date_normalized,
            "label_enum_ok": self.label_enum_ok,
            "evidence_ok": self.evidence_ok,
            "relation": self.relation,
            "hard_four_ok": self.hard_four_ok,
            "is_complete": self.is_complete,
            "status": self.status,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "AdjudicationQuality":
        return cls(
            sample_id=str(d["sample_id"]),
            reason_ok=bool(d["reason_ok"]),
            reason_length=int(d["reason_length"]),
            info_chars=int(d["info_chars"]),
            distinct_chars=int(d["distinct_chars"]),
            rule_ok=bool(d["rule_ok"]),
            missing_rule_ids=[str(x) for x in d.get("missing_rule_ids", [])],
            adjudicator_ok=bool(d["adjudicator_ok"]),
            date_ok=bool(d["date_ok"]),
            date_normalized=str(d.get("date_normalized", "")),
            label_enum_ok=bool(d["label_enum_ok"]),
            evidence_ok=bool(d["evidence_ok"]),
            relation=str(d["relation"]),
            hard_four_ok=bool(d["hard_four_ok"]),
            is_complete=bool(d["is_complete"]),
            status=str(d["status"]),
            issues=[str(x) for x in d.get("issues", [])],
        )


@dataclass
class VoteComparison:
    """多数投票 / 加权投票与最终金标准标签的对照记录（不覆盖裁决）。"""

    sample_id: str
    gold_label: str
    majority_label: str
    majority_is_tie: bool
    weighted_label: str
    weighted_is_tie: bool
    majority_matches_gold: bool
    weighted_matches_gold: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "gold_label": self.gold_label,
            "majority_label": self.majority_label,
            "majority_is_tie": self.majority_is_tie,
            "weighted_label": self.weighted_label,
            "weighted_is_tie": self.weighted_is_tie,
            "majority_matches_gold": self.majority_matches_gold,
            "weighted_matches_gold": self.weighted_matches_gold,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "VoteComparison":
        return cls(
            sample_id=str(d["sample_id"]),
            gold_label=str(d["gold_label"]),
            majority_label=str(d.get("majority_label", "")),
            majority_is_tie=bool(d.get("majority_is_tie", False)),
            weighted_label=str(d.get("weighted_label", "")),
            weighted_is_tie=bool(d.get("weighted_is_tie", False)),
            majority_matches_gold=bool(d.get("majority_matches_gold", False)),
            weighted_matches_gold=bool(d.get("weighted_matches_gold", False)),
        )


@dataclass
class GoldRecord:
    """冻结集中的一个金标准条目。content_fingerprint 只对它做内容寻址。"""

    sample_id: str
    gold_label: str
    source: str
    relation: str
    label_a: str
    label_b: str
    n_votes: int
    majority_label: str
    majority_is_tie: bool
    weighted_label: str
    weighted_is_tie: bool
    adjudication_ref: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "gold_label": self.gold_label,
            "source": self.source,
            "relation": self.relation,
            "label_a": self.label_a,
            "label_b": self.label_b,
            "n_votes": self.n_votes,
            "majority_label": self.majority_label,
            "majority_is_tie": self.majority_is_tie,
            "weighted_label": self.weighted_label,
            "weighted_is_tie": self.weighted_is_tie,
            "adjudication_ref": self.adjudication_ref,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "GoldRecord":
        return cls(
            sample_id=str(d["sample_id"]),
            gold_label=str(d["gold_label"]),
            source=str(d["source"]),
            relation=str(d["relation"]),
            label_a=str(d.get("label_a", "")),
            label_b=str(d.get("label_b", "")),
            n_votes=int(d.get("n_votes", 0)),
            majority_label=str(d.get("majority_label", "")),
            majority_is_tie=bool(d.get("majority_is_tie", False)),
            weighted_label=str(d.get("weighted_label", "")),
            weighted_is_tie=bool(d.get("weighted_is_tie", False)),
            adjudication_ref=str(d.get("adjudication_ref", "")),
        )


@dataclass
class SemanticVersion:
    """语义化版本号 major.minor.patch。"""

    major: int = 1
    minor: int = 0
    patch: int = 0

    def to_str(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def to_dict(self) -> dict[str, Any]:
        return {"major": self.major, "minor": self.minor, "patch": self.patch}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "SemanticVersion":
        return cls(major=int(d["major"]), minor=int(d["minor"]),
                   patch=int(d["patch"]))

    @classmethod
    def from_str(cls, text: str) -> "SemanticVersion":
        match = _SEMVER_RE.match(str(text).strip())
        if not match:
            raise VersionError(f"非法语义化版本号：{text!r}")
        return cls(major=int(match.group(1)), minor=int(match.group(2)),
                   patch=int(match.group(3)))

    def bump(self, level: str) -> "SemanticVersion":
        if level == "major":
            return SemanticVersion(self.major + 1, 0, 0)
        if level == "minor":
            return SemanticVersion(self.major, self.minor + 1, 0)
        if level == "patch":
            return SemanticVersion(self.major, self.minor, self.patch + 1)
        raise VersionError(f"未知版本递增级别：{level!r}")


@dataclass
class GoldInput:
    """load_gold_input 的产物：一次执行的全部输入视图。"""

    samples: list[GoldSample]
    label_enum: list[str]
    rules: list[Rule]
    weights: dict[str, float]
    reference_date: str
    config: dict[str, Any]
    data_origin: str
    previous_freeze: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples": [s.to_dict() for s in self.samples],
            "label_enum": list(self.label_enum),
            "rules": [r.to_dict() for r in self.rules],
            "weights": dict(self.weights),
            "reference_date": self.reference_date,
            "config": dict(self.config),
            "data_origin": self.data_origin,
            "previous_freeze": self.previous_freeze,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "GoldInput":
        prev = d.get("previous_freeze")
        return cls(
            samples=[GoldSample.from_dict(s) for s in d.get("samples", [])],
            label_enum=[str(x) for x in d.get("label_enum", [])],
            rules=[Rule.from_dict(r) for r in d.get("rules", [])],
            weights={str(k): float(v) for k, v in d.get("weights", {}).items()},
            reference_date=str(d.get("reference_date", "")),
            config=dict(d.get("config", {})),
            data_origin=str(d.get("data_origin", "")),
            previous_freeze=dict(prev) if isinstance(prev, Mapping) else None,
        )


@dataclass
class GoldStandard:
    """完整金标准：冻结集 + 裁决明细 + 质量校验 + 投票对照 + 版本/冻结信息。"""

    samples_count: int
    gold_records: list[GoldRecord]
    adjudications: list[Adjudication]
    qualities: list[AdjudicationQuality]
    vote_comparison: list[VoteComparison]
    rules: list[Rule]
    label_enum: list[str]
    version: str
    frozen_at: str
    frozen_fingerprint: str
    changelog: list[dict[str, Any]]
    statistics: dict[str, Any]
    coverage: dict[str, Any]
    config_snapshot: dict[str, Any]
    data_origin: str

    @property
    def version_id(self) -> str:
        return f"{GOLD_VERSION_PREFIX}-{self.version}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples_count": self.samples_count,
            "gold_records": [r.to_dict() for r in self.gold_records],
            "adjudications": [a.to_dict() for a in self.adjudications],
            "qualities": [q.to_dict() for q in self.qualities],
            "vote_comparison": [v.to_dict() for v in self.vote_comparison],
            "rules": [r.to_dict() for r in self.rules],
            "label_enum": list(self.label_enum),
            "version": self.version,
            "version_id": self.version_id,
            "frozen_at": self.frozen_at,
            "frozen_fingerprint": self.frozen_fingerprint,
            "fingerprint_algorithm": FINGERPRINT_ALGORITHM,
            "changelog": [dict(x) for x in self.changelog],
            "statistics": dict(self.statistics),
            "coverage": dict(self.coverage),
            "config_snapshot": dict(self.config_snapshot),
            "data_origin": self.data_origin,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "GoldStandard":
        version = str(d["version"])
        return cls(
            samples_count=int(d.get("samples_count", 0)),
            gold_records=[GoldRecord.from_dict(r) for r in d.get("gold_records", [])],
            adjudications=[Adjudication.from_dict(a)
                           for a in d.get("adjudications", [])],
            qualities=[AdjudicationQuality.from_dict(q)
                       for q in d.get("qualities", [])],
            vote_comparison=[VoteComparison.from_dict(v)
                             for v in d.get("vote_comparison", [])],
            rules=[Rule.from_dict(r) for r in d.get("rules", [])],
            label_enum=[str(x) for x in d.get("label_enum", [])],
            version=version,
            frozen_at=str(d.get("frozen_at", "")),
            frozen_fingerprint=str(d.get("frozen_fingerprint", "")),
            changelog=[dict(x) for x in d.get("changelog", [])],
            statistics=dict(d.get("statistics", {})),
            coverage=dict(d.get("coverage", {})),
            config_snapshot=dict(d.get("config_snapshot", {})),
            data_origin=str(d.get("data_origin", "")),
        )


# ---------------------------------------------------------------------------
# 3. 内联工具函数：文本规范化 / 数值内核 / 解析
# ---------------------------------------------------------------------------

def normalize_whitespace(text: str) -> str:
    """折叠任意空白为单个空格并去首尾空白。"""
    return " ".join(str(text).split())


def fold_unicode(text: str) -> str:
    """NFKC 折叠全角/兼容字符，用于标签与标识符比较。"""
    return unicodedata.normalize("NFKC", str(text))


def normalize_label(text: str) -> str:
    """标签规范化：Unicode 折叠 + 去首尾空白。"""
    return fold_unicode(text).strip()


def validate_label_token(label: str) -> str:
    """校验标签是合法的机器可读记号（无空格的控制字符）。"""
    norm = normalize_label(label)
    if not norm:
        raise LabelEnumError("空标签")
    if not _LABEL_RE.match(norm):
        raise LabelEnumError(f"标签含非法字符：{label!r}")
    return norm


def validate_sample_id(sample_id: str) -> str:
    norm = fold_unicode(sample_id).strip()
    if not norm or not _SAMPLE_ID_RE.match(norm):
        raise InputSchemaError(f"非法样本 ID：{sample_id!r}")
    return norm


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离，用于标签拼写纠错建议。

    已知参考值：levenshtein("kitten", "sitting") == 3。
    """
    a, b = str(left), str(right)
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


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（与常见统计口径一致）。

    已知参考值：percentile([1, 2, 3, 4], 0.5) == 2.5。
    """
    if not values:
        raise ValueError("分位数需要非空序列")
    ordered = sorted(float(v) for v in values)
    if p <= 0.0:
        return ordered[0]
    if p >= 1.0:
        return ordered[-1]
    position = p * (len(ordered) - 1)
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def canonical_json(obj: Any) -> str:
    """确定性 JSON：排序键 + 紧凑分隔符，保证内容寻址可复现。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def content_fingerprint(records: Sequence[GoldRecord]) -> str:
    """冻结指纹：对按 sample_id 排序后的金标准条目做 SHA-256 内容寻址。

    顺序无关（先排序），但任何字段变更 / 增删条目都会改变指纹。
    """
    payload = canonical_json(
        [r.to_dict() for r in sorted(records, key=lambda x: x.sample_id)]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def detect_freeze_violation(frozen_fingerprint: str,
                            records: Sequence[GoldRecord]) -> dict[str, Any]:
    """「冻结指纹 vs 当前重算指纹」比对：不一致即判违规。"""
    current = content_fingerprint(records)
    match = current == frozen_fingerprint
    return {
        "violation": not match,
        "match": match,
        "frozen_fingerprint": frozen_fingerprint,
        "current_fingerprint": current,
    }


def nearest_enum_label(label: str, label_enum: Iterable[str]) -> str | None:
    """用编辑距离给出枚举中最接近的合法标签，用于拼写纠错提示。"""
    candidates = list(label_enum)
    if not candidates:
        return None
    ranked = sorted(candidates, key=lambda c: (levenshtein(label, c), c))
    return ranked[0]


def parse_iso_date(raw: Any) -> date:
    """严格解析 YYYY-MM-DD，非法格式抛 InputSchemaError。"""
    text = str(raw).strip()
    if not _ISO_DATE_RE.match(text):
        raise InputSchemaError(f"日期格式不是 YYYY-MM-DD：{raw!r}")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise InputSchemaError(f"非法日历日期：{raw!r}") from exc


def validate_adjudication_date(raw: Any, reference: date,
                               min_date: date,
                               future_tolerance_days: int) -> dict[str, Any]:
    """裁决日期有效性校验：格式合法 + 落在 [min_date, reference+容忍] 窗口内。"""
    try:
        parsed = parse_iso_date(raw)
    except InputSchemaError:
        return {"ok": False, "date": "", "reason": "date_format_invalid"}
    upper = reference + timedelta(days=int(future_tolerance_days))
    if parsed < min_date:
        return {"ok": False, "date": parsed.isoformat(),
                "reason": "date_before_min"}
    if parsed > upper:
        return {"ok": False, "date": parsed.isoformat(),
                "reason": "date_in_future"}
    return {"ok": True, "date": parsed.isoformat(), "reason": "date_valid"}


def parse_semantic_version(text: str) -> SemanticVersion:
    """模块级包装：解析语义化版本号。"""
    return SemanticVersion.from_str(text)


def bump_version(version: SemanticVersion, level: str) -> SemanticVersion:
    """模块级包装：按 major/minor/patch 递增版本号。"""
    return version.bump(level)


# ---------------------------------------------------------------------------
# 4. 核心裁决校验与投票计算
# ---------------------------------------------------------------------------

def check_reason_explainability(reason: str, min_chars: int) -> dict[str, Any]:
    """裁决理由「可解释内容长度」校验。

    要求：规范化后长度 >= min_chars；去除标点空白后的信息字符数达标；
    字符多样性达标；不是全重复字符；不含平凡标记。
    """
    text = normalize_whitespace(reason)
    info_chars = sum(
        1 for ch in text
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff"
    )
    distinct = len(set(ch for ch in text if ch.isalnum()
                       or "\u4e00" <= ch <= "\u9fff"))
    lower = text.lower()
    trivial = any(marker in lower for marker in TRIVIAL_MARKERS)
    length_ok = len(text) >= int(min_chars)
    info_ok = info_chars >= max(1, int(min_chars * 0.5))
    variety_ok = distinct >= 4
    ok = bool(length_ok and info_ok and variety_ok and not trivial)
    return {
        "ok": ok, "length": len(text), "info_chars": info_chars,
        "distinct_chars": distinct, "length_ok": length_ok,
        "info_ok": info_ok, "variety_ok": variety_ok, "trivial": trivial,
    }


def validate_rule_references(rule_ids: Sequence[Any],
                             rule_registry: Mapping[str, str]) -> dict[str, Any]:
    """依据规则存在性校验：非空、且每个 rule_id 都在规则表中登记。"""
    ids = [str(x).strip() for x in rule_ids if str(x).strip()]
    missing = [rid for rid in ids if rid not in rule_registry]
    return {
        "ok": bool(ids) and not missing,
        "ids": ids,
        "missing": missing,
        "empty": not ids,
    }


def classify_label_relation(gold_label: str, label_a: str,
                            label_b: str) -> str:
    """裁决标签与两方标签的关系分类：一致 / 采纳其一 / 第三标签。"""
    if label_a == label_b:
        return RELATION_AGREEMENT if gold_label == label_a else RELATION_THIRD
    if gold_label == label_a:
        return RELATION_ADOPT_A
    if gold_label == label_b:
        return RELATION_ADOPT_B
    return RELATION_THIRD


def majority_vote(votes: Sequence[AnnotationVote]) -> dict[str, Any]:
    """多数投票：逐标签计票，票数降序 / 标签升序稳定排序。

    平局时不给出 winner（返回 None），因为平局不能代替人工裁决。
    """
    counts: dict[str, int] = {}
    for vote in votes:
        counts[vote.label] = counts.get(vote.label, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    if not ordered:
        return {"counts": {}, "winner": None, "top_count": 0,
                "is_tie": False, "tied_labels": [], "total_votes": 0}
    top_count = ordered[0][1]
    tied = [lab for lab, c in ordered if c == top_count]
    return {
        "counts": dict(ordered),
        "winner": tied[0] if len(tied) == 1 else None,
        "top_count": top_count,
        "is_tie": len(tied) > 1,
        "tied_labels": tied,
        "total_votes": len(votes),
    }


def weighted_vote(votes: Sequence[AnnotationVote],
                  weights: Mapping[str, float],
                  default_weight: float = DEFAULT_WEIGHT) -> dict[str, Any]:
    """加权投票：按标注者权重累加，权重缺失者用 default_weight。

    与多数投票口径不同：票数少但权重高的一方可能胜出。平局同样不给 winner。
    """
    totals: dict[str, float] = {}
    for vote in votes:
        weight = float(weights.get(vote.annotator, default_weight))
        totals[vote.label] = totals.get(vote.label, 0.0) + weight
    ordered = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    if not ordered:
        return {"weighted_totals": {}, "winner": None, "top_weight": 0.0,
                "is_tie": False, "tied_labels": []}
    top_weight = ordered[0][1]
    tied = [lab for lab, t in ordered if abs(t - top_weight) < 1e-9]
    return {
        "weighted_totals": {lab: round(t, 6) for lab, t in ordered},
        "winner": tied[0] if len(tied) == 1 else None,
        "top_weight": round(top_weight, 6),
        "is_tie": len(tied) > 1,
        "tied_labels": tied,
    }


def percent_agreement(pairs: Sequence[tuple[str, str]]) -> float:
    """两方标签的百分比一致率。"""
    if not pairs:
        return 0.0
    return sum(1 for a, b in pairs if a == b) / len(pairs)


def validate_adjudication(adj: Adjudication, *,
                          label_enum: frozenset[str],
                          rule_registry: Mapping[str, str],
                          reference: date,
                          config: Mapping[str, Any]) -> AdjudicationQuality:
    """逐字段校验一条人工裁决，产出可复核的 AdjudicationQuality。

    四项硬判定（缺一即不合格）：非空且可解释的裁决理由、依据规则存在、
    裁决人非空、有效日期。另校验裁决标签枚举合法性与证据引用完整性。
    """
    reason = check_reason_explainability(adj.reason, config["min_reason_chars"])
    rules = validate_rule_references(adj.rule_ids, rule_registry)
    adjudicator_ok = bool(str(adj.adjudicator).strip())
    date_check = validate_adjudication_date(
        adj.adjudication_date, reference,
        parse_iso_date(config["date_min"]),
        int(config["future_tolerance_days"]),
    )
    label_ok = adj.adjudicated_label in label_enum
    evidence_ok = (len(adj.evidence_refs) >= int(config["min_evidence_refs"])
                   and all(str(x).strip() for x in adj.evidence_refs))
    relation = classify_label_relation(
        adj.adjudicated_label, adj.label_a, adj.label_b)
    issues: list[str] = []
    if not reason["ok"]:
        issues.append("reason_not_explainable")
    if not rules["ok"]:
        issues.append("rule_reference_missing")
    if not adjudicator_ok:
        issues.append("adjudicator_missing")
    if not date_check["ok"]:
        issues.append("date_invalid")
    if not label_ok:
        issues.append("label_out_of_enum")
    if not evidence_ok:
        issues.append("evidence_ref_missing")
    hard_four_ok = (reason["ok"] and rules["ok"]
                    and adjudicator_ok and date_check["ok"])
    is_complete = hard_four_ok and label_ok and evidence_ok
    return AdjudicationQuality(
        sample_id=adj.sample_id,
        reason_ok=reason["ok"],
        reason_length=reason["length"],
        info_chars=reason["info_chars"],
        distinct_chars=reason["distinct_chars"],
        rule_ok=rules["ok"],
        missing_rule_ids=rules["missing"],
        adjudicator_ok=adjudicator_ok,
        date_ok=date_check["ok"],
        date_normalized=date_check["date"],
        label_enum_ok=label_ok,
        evidence_ok=evidence_ok,
        relation=relation,
        hard_four_ok=hard_four_ok,
        is_complete=is_complete,
        status=STATUS_CLOSED if is_complete else STATUS_REJECTED,
        issues=issues,
    )


# ---------------------------------------------------------------------------
# 5. 版本与变更日志
# ---------------------------------------------------------------------------

def make_changelog_entry(seq: int, version: str, frozen_at: str,
                         change_type: str, previous_fp: str,
                         new_fp: str, note: str) -> dict[str, Any]:
    return {
        "seq": seq,
        "version": version,
        "timestamp": frozen_at,
        "change_type": change_type,
        "previous_fingerprint": previous_fp,
        "new_fingerprint": new_fp,
        "note": note,
    }


def resolve_version(previous_freeze: dict[str, Any] | None,
                    fingerprint: str, config: Mapping[str, Any],
                    frozen_at: str) -> tuple[str, list[dict[str, Any]]]:
    """依据上一冻结记录决定本轮语义化版本，并累积版本变更日志。

    无上一记录 -> 起始版本 + initial_freeze 一条；
    指纹相同    -> 版本不变 + no_content_change 一条；
    指纹不同    -> 按级别递增 + content_revision 一条。
    """
    start = str(config["version_start"])
    bump = str(config["version_bump"])
    if bump not in VERSION_BUMPS:
        bump = DEFAULT_VERSION_BUMP
    if not isinstance(previous_freeze, dict):
        version = parse_semantic_version(start).to_str()
        entry = make_changelog_entry(
            1, version, frozen_at, CHANGE_INITIAL, "", fingerprint,
            "首轮金标准冻结，登记内容指纹与语义化版本")
        return version, [entry]
    previous_version = str(previous_freeze.get("version", start))
    previous_fp = str(previous_freeze.get("frozen_fingerprint", ""))
    parsed = parse_semantic_version(previous_version).to_str()
    history = [dict(x) for x in previous_freeze.get("changelog", [])
               if isinstance(x, dict)]
    if previous_fp == fingerprint:
        version = parsed
        change_type = CHANGE_NOOP
        note = "冻结内容与上一版本指纹一致，版本号保持不变"
    else:
        version = bump_version(parse_semantic_version(parsed), bump).to_str()
        change_type = CHANGE_REVISION
        note = "冻结内容相对上一版本发生变化，按语义化版本递增并登记新指纹"
    entry = make_changelog_entry(
        len(history) + 1, version, frozen_at, change_type,
        previous_fp, fingerprint, note)
    history.append(entry)
    return version, history


# ---------------------------------------------------------------------------
# 6. 核心算法：从输入构建金标准（含逐条闭环校验）
# ---------------------------------------------------------------------------

def compute_statistics(samples: Sequence[GoldSample],
                       records: Sequence[GoldRecord],
                       qualities: Sequence[AdjudicationQuality],
                       comparisons: Sequence[VoteComparison],
                       label_pairs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """裁决统计与分歧解决率：全部由真实复算得出。"""
    n_samples = len(samples)
    n_gold = len(records)
    n_agreement = sum(1 for r in records if r.source == SOURCE_AGREEMENT)
    n_disputes = sum(1 for r in records if r.source == SOURCE_ADJUDICATION)
    n_resolved = sum(1 for q in qualities
                     if q.is_complete and q.status == STATUS_CLOSED)
    resolution_rate = (n_resolved / n_disputes) if n_disputes else 1.0
    relation_counts = dict(sorted(Counter(r.relation for r in records).items()))
    source_counts = dict(sorted(Counter(r.source for r in records).items()))
    reason_lengths = [q.reason_length for q in qualities]
    p50 = percentile(reason_lengths, 0.5) if reason_lengths else 0.0
    p90 = percentile(reason_lengths, 0.9) if reason_lengths else 0.0
    majority_match = sum(1 for c in comparisons if c.majority_matches_gold)
    weighted_match = sum(1 for c in comparisons if c.weighted_matches_gold)
    majority_decisive = sum(1 for c in comparisons if not c.majority_is_tie)
    weighted_decisive = sum(1 for c in comparisons if not c.weighted_is_tie)
    rule_usage: dict[str, int] = {}
    for q in qualities:
        for rid in q.missing_rule_ids:
            rule_usage[rid] = rule_usage.get(rid, 0) + 1
    return {
        "n_input_samples": n_samples,
        "n_gold_items": n_gold,
        "n_agreement_samples": n_agreement,
        "n_dispute_samples": n_disputes,
        "n_resolved_disputes": n_resolved,
        "resolution_rate": resolution_rate,
        "agreement_rate": percent_agreement(label_pairs),
        "relation_counts": relation_counts,
        "source_counts": source_counts,
        "reason_length_min": min(reason_lengths) if reason_lengths else 0,
        "reason_length_max": max(reason_lengths) if reason_lengths else 0,
        "reason_length_p50": p50,
        "reason_length_p90": p90,
        "majority_matches_gold": majority_match,
        "weighted_matches_gold": weighted_match,
        "majority_decisive_count": majority_decisive,
        "weighted_decisive_count": weighted_decisive,
        "vote_match_rate": (majority_match / n_gold) if n_gold else 0.0,
        "missing_rule_usage": rule_usage,
    }


def compute_coverage(samples: Sequence[GoldSample],
                     records: Sequence[GoldRecord]) -> dict[str, Any]:
    """逐样本覆盖度：金标准条目数必须等于输入样本数，ID 集合完全一致。"""
    input_ids = [s.sample_id for s in samples]
    gold_ids = [r.sample_id for r in records]
    n_samples = len(input_ids)
    return {
        "n_input_samples": n_samples,
        "n_gold_items": len(gold_ids),
        "counts_equal": n_samples == len(gold_ids),
        "ids_identical": sorted(input_ids) == sorted(gold_ids),
        "unique_input_ids": len(set(input_ids)) == n_samples,
        "unique_gold_ids": len(set(gold_ids)) == len(gold_ids),
        "coverage_ratio": (len(gold_ids) / n_samples) if n_samples else 0.0,
        "missing_ids": sorted(set(input_ids) - set(gold_ids)),
        "extra_ids": sorted(set(gold_ids) - set(input_ids)),
    }


def build_gold_standard(dataset: GoldInput, config: Mapping[str, Any], *,
                        frozen_at: str,
                        data_origin: str) -> GoldStandard:
    """把输入样本裁决成冻结金标准；任何分歧不合格即抛 AdjudicationError。

    一致样本：gold = 两方共同标签（source=agreement）。
    分歧样本：gold = 人工裁决标签（source=adjudication），投票仅为对照。
    """
    if not dataset.samples:
        raise InputSchemaError("空样本集合，无法构建金标准")
    label_enum = frozenset(dataset.label_enum)
    rule_registry = {r.rule_id: r.statement for r in dataset.rules}
    reference = parse_iso_date(dataset.reference_date)
    records: list[GoldRecord] = []
    adjudications: list[Adjudication] = []
    qualities: list[AdjudicationQuality] = []
    comparisons: list[VoteComparison] = []
    label_pairs: list[tuple[str, str]] = []

    for sample in dataset.samples:
        label_pairs.append((sample.label_a, sample.label_b))
        majority = majority_vote(sample.votes)
        weighted = weighted_vote(sample.votes, dataset.weights,
                                 float(config["default_weight"]))
        if not sample.is_dispute:
            gold_label = sample.label_a
            source = SOURCE_AGREEMENT
            relation = RELATION_AGREEMENT
            adj_ref = ""
        else:
            if sample.adjudication is None:
                raise AdjudicationError(
                    f"样本 {sample.sample_id} 为分歧但缺人工裁决记录")
            quality = validate_adjudication(
                sample.adjudication,
                label_enum=label_enum,
                rule_registry=rule_registry,
                reference=reference,
                config=config,
            )
            qualities.append(quality)
            if not quality.is_complete:
                raise AdjudicationError(
                    f"样本 {sample.sample_id} 裁决不合格："
                    f"{','.join(quality.issues)}")
            adjudications.append(sample.adjudication)
            gold_label = sample.adjudication.adjudicated_label
            source = SOURCE_ADJUDICATION
            relation = quality.relation
            adj_ref = sample.sample_id

        records.append(GoldRecord(
            sample_id=sample.sample_id,
            gold_label=gold_label,
            source=source,
            relation=relation,
            label_a=sample.label_a,
            label_b=sample.label_b,
            n_votes=len(sample.votes),
            majority_label=majority["winner"] or "",
            majority_is_tie=majority["is_tie"],
            weighted_label=weighted["winner"] or "",
            weighted_is_tie=weighted["is_tie"],
            adjudication_ref=adj_ref,
        ))
        comparisons.append(VoteComparison(
            sample_id=sample.sample_id,
            gold_label=gold_label,
            majority_label=majority["winner"] or "",
            majority_is_tie=majority["is_tie"],
            weighted_label=weighted["winner"] or "",
            weighted_is_tie=weighted["is_tie"],
            majority_matches_gold=(majority["winner"] == gold_label),
            weighted_matches_gold=(weighted["winner"] == gold_label),
        ))

    fingerprint = content_fingerprint(records)
    version, changelog = resolve_version(
        dataset.previous_freeze, fingerprint, config, frozen_at)
    statistics = compute_statistics(
        dataset.samples, records, qualities, comparisons, label_pairs)
    coverage = compute_coverage(dataset.samples, records)
    return GoldStandard(
        samples_count=len(dataset.samples),
        gold_records=records,
        adjudications=adjudications,
        qualities=qualities,
        vote_comparison=comparisons,
        rules=list(dataset.rules),
        label_enum=list(dataset.label_enum),
        version=version,
        frozen_at=frozen_at,
        frozen_fingerprint=fingerprint,
        changelog=changelog,
        statistics=statistics,
        coverage=coverage,
        config_snapshot=dict(config),
        data_origin=data_origin,
    )


def run_tamper_probes(frozen_fingerprint: str,
                      records: Sequence[GoldRecord]) -> list[dict[str, Any]]:
    """冻结集变更检测探针：三类变更都必须被 detect_freeze_violation 判违规。

    1) 改一个条目的金标准标签；2) 删去最后一个条目；3) 追加一个新条目。
    """
    probes: list[dict[str, Any]] = []
    baseline = [GoldRecord.from_dict(r.to_dict()) for r in records]

    edited = [GoldRecord.from_dict(r.to_dict()) for r in records]
    edited[0].gold_label = edited[0].gold_label + "_altered"
    check_edited = detect_freeze_violation(frozen_fingerprint, edited)
    probes.append({
        "mutation": "label_edit",
        "detected": check_edited["violation"],
        "fingerprint_changed": check_edited["current_fingerprint"] != frozen_fingerprint,
    })

    dropped = baseline[:-1]
    check_dropped = detect_freeze_violation(frozen_fingerprint, dropped)
    probes.append({
        "mutation": "record_drop",
        "detected": check_dropped["violation"],
        "fingerprint_changed": check_dropped["current_fingerprint"] != frozen_fingerprint,
    })

    extra = GoldRecord.from_dict(baseline[-1].to_dict())
    extra.sample_id = baseline[-1].sample_id + "_extra"
    added = baseline + [extra]
    check_added = detect_freeze_violation(frozen_fingerprint, added)
    probes.append({
        "mutation": "record_add",
        "detected": check_added["violation"],
        "fingerprint_changed": check_added["current_fingerprint"] != frozen_fingerprint,
    })

    unchanged = detect_freeze_violation(frozen_fingerprint, baseline)
    probes.append({
        "mutation": "unchanged_control",
        "detected": unchanged["violation"],
        "fingerprint_changed": unchanged["current_fingerprint"] != frozen_fingerprint,
    })
    return probes


# ---------------------------------------------------------------------------
# 7. 配置与输入装载（require_input / optional_input / upstream 数据血缘）
# ---------------------------------------------------------------------------

def effective_config(ctx: Any) -> dict[str, Any]:
    """读取方法学参数，允许 config.json / ctx.config_value() 覆盖默认值。"""
    bump = str(ctx.config_value("gold_version_bump", DEFAULT_VERSION_BUMP))
    if bump not in VERSION_BUMPS:
        bump = DEFAULT_VERSION_BUMP
    return {
        "min_reason_chars": int(ctx.config_value(
            "gold_min_reason_chars", DEFAULT_MIN_REASON_CHARS)),
        "min_evidence_refs": int(ctx.config_value(
            "gold_min_evidence_refs", DEFAULT_MIN_EVIDENCE_REFS)),
        "default_weight": float(ctx.config_value(
            "gold_default_weight", DEFAULT_WEIGHT)),
        "date_min": str(ctx.config_value("gold_date_min", DEFAULT_DATE_MIN)),
        "future_tolerance_days": int(ctx.config_value(
            "gold_future_tolerance_days", DEFAULT_FUTURE_TOLERANCE_DAYS)),
        "version_bump": bump,
        "version_start": str(ctx.config_value(
            "gold_version_start", DEFAULT_VERSION_START)),
    }


def parse_sample(raw: Any, *, label_enum: frozenset[str],
                 index: int) -> GoldSample:
    """解析并严格校验一个输入样本；分歧样本必须自带 adjudication。"""
    if not isinstance(raw, Mapping):
        raise InputSchemaError(f"第 {index + 1} 个样本不是对象")
    sample_id = validate_sample_id(raw.get("sample_id", ""))
    label_a = validate_label_token(raw.get("label_a", ""))
    label_b = validate_label_token(raw.get("label_b", ""))
    if label_a not in label_enum or label_b not in label_enum:
        raise LabelEnumError(f"样本 {sample_id} 存在枚举外标签")
    raw_votes = raw.get("votes", [])
    if not isinstance(raw_votes, (list, tuple)) or len(raw_votes) < 2:
        raise InputSchemaError(f"样本 {sample_id} 至少需要两方投票")
    votes: list[AnnotationVote] = []
    for pos, item in enumerate(raw_votes):
        if not isinstance(item, Mapping):
            raise InputSchemaError(f"样本 {sample_id} 第 {pos + 1} 票不是对象")
        lab = validate_label_token(item.get("label", ""))
        if lab not in label_enum:
            raise LabelEnumError(f"样本 {sample_id} 投票标签 {lab!r} 不在枚举内")
        annotator = str(item.get("annotator", "")).strip()
        if not annotator:
            raise InputSchemaError(f"样本 {sample_id} 第 {pos + 1} 票缺标注者")
        votes.append(AnnotationVote(annotator=annotator, label=lab))
    if votes[0].label != label_a or votes[1].label != label_b:
        raise InputSchemaError(
            f"样本 {sample_id} 前两方投票与 label_a/label_b 不一致")
    raw_adj = raw.get("adjudication")
    adjudication: Adjudication | None = None
    if label_a != label_b:
        if not isinstance(raw_adj, Mapping):
            raise AdjudicationError(f"分歧样本 {sample_id} 缺人工裁决记录")
        adjudication = Adjudication(
            sample_id=sample_id, label_a=label_a, label_b=label_b,
            adjudicated_label=str(raw_adj.get("adjudicated_label", "")),
            reason=str(raw_adj.get("reason", "")),
            adjudicator=str(raw_adj.get("adjudicator", "")),
            adjudication_date=str(raw_adj.get("adjudication_date", "")),
            rule_ids=[str(x) for x in raw_adj.get("rule_ids", [])],
            evidence_refs=[str(x) for x in raw_adj.get("evidence_refs", [])],
        )
    return GoldSample(sample_id=sample_id, label_a=label_a, label_b=label_b,
                      votes=votes, adjudication=adjudication)


def load_gold_input(ctx: Any, config: Mapping[str, Any]) -> GoldInput:
    """装载 051_input.json（必需）与 051_previous_freeze.json（可选）。

    require_input 会把输入文件的 SHA-256 写入 data_origins 血缘；
    optional 的上一冻结记录缺失不视为失败，仅影响版本起点。
    """
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, dict):
        raise InputSchemaError("051_input 顶层必须是对象")
    if ctx.mode == "selftest":
        if data.get("synthetic") is not True or \
                "SYNTHETIC" not in str(data.get("notice", "")).upper():
            raise InputSchemaError("自检材料缺 synthetic / notice 标记")

    raw_enum = data.get("label_enum", [])
    if not isinstance(raw_enum, (list, tuple)) or len(raw_enum) < 2:
        raise InputSchemaError("label_enum 至少需两个标签")
    label_enum_list = [validate_label_token(x) for x in raw_enum]
    if len(set(label_enum_list)) != len(label_enum_list):
        raise LabelEnumError("label_enum 含重复标签")
    label_enum = frozenset(label_enum_list)

    raw_rules = data.get("rules", [])
    if not isinstance(raw_rules, (list, tuple)) or not raw_rules:
        raise InputSchemaError("rules 规则表不能为空")
    rules: list[Rule] = []
    for item in raw_rules:
        if not isinstance(item, Mapping):
            raise InputSchemaError("规则条目不是对象")
        rid = str(item.get("rule_id", "")).strip()
        if not rid:
            raise InputSchemaError("规则缺 rule_id")
        rules.append(Rule(rule_id=rid,
                          statement=str(item.get("statement", ""))))
    if len({r.rule_id for r in rules}) != len(rules):
        raise InputSchemaError("规则表含重复 rule_id")

    raw_weights = data.get("annotator_weights", {})
    if not isinstance(raw_weights, Mapping):
        raise InputSchemaError("annotator_weights 必须是对象")
    weights = {str(k): float(v) for k, v in raw_weights.items()}

    if data.get("reference_date"):
        reference = parse_iso_date(data["reference_date"]).isoformat()
    else:
        reference = datetime.now(timezone.utc).date().isoformat()

    raw_samples = data.get("samples", [])
    if not isinstance(raw_samples, (list, tuple)) or not raw_samples:
        raise InputSchemaError("samples 不能为空")
    samples = [parse_sample(raw, label_enum=label_enum, index=i)
               for i, raw in enumerate(raw_samples)]
    ids = [s.sample_id for s in samples]
    if len(set(ids)) != len(ids):
        raise InputSchemaError("样本 sample_id 重复")

    previous = ctx.optional_input(INPUT_PREVIOUS_FREEZE, kind="json")
    if previous is not None and not isinstance(previous, dict):
        raise InputSchemaError("051_previous_freeze 顶层必须是对象")
    origin = ctx.data_origins[-1]["origin"] if ctx.data_origins else "UNKNOWN"
    return GoldInput(
        samples=samples,
        label_enum=label_enum_list,
        rules=rules,
        weights=weights,
        reference_date=reference,
        config=dict(config),
        data_origin=origin,
        previous_freeze=previous,
    )


# ---------------------------------------------------------------------------
# 8. 多格式渲染（JSON 主产物 + CSV / JSONL / Markdown + 冻结记录）
# ---------------------------------------------------------------------------

def _csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (dict, list, tuple)):
        return canonical_json(value)
    return value


def render_csv_text(rows: Sequence[Mapping[str, Any]],
                    fieldnames: Sequence[str]) -> str:
    """纯标准库 CSV 渲染，返回可被 csv.DictReader 读回的文本。"""
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(fieldnames),
                            extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_cell(row.get(k)) for k in fieldnames})
    return buffer.getvalue()


def render_jsonl_text(records: Iterable[Mapping[str, Any]]) -> str:
    """纯标准库 JSONL 渲染，每行一条独立 JSON 对象。"""
    lines = [canonical_json(rec) for rec in records]
    return "\n".join(lines) + ("\n" if lines else "")


def render_gold_csv_rows(gold: GoldStandard) -> list[dict[str, Any]]:
    return [
        {
            "sample_id": r.sample_id,
            "label_a": r.label_a,
            "label_b": r.label_b,
            "gold_label": r.gold_label,
            "source": r.source,
            "relation": r.relation,
            "n_votes": r.n_votes,
            "majority_label": r.majority_label or "(tie)",
            "majority_is_tie": r.majority_is_tie,
            "weighted_label": r.weighted_label or "(tie)",
            "weighted_is_tie": r.weighted_is_tie,
            "adjudication_ref": r.adjudication_ref,
        }
        for r in gold.gold_records
    ]


def render_vote_csv_rows(gold: GoldStandard) -> list[dict[str, Any]]:
    return [v.to_dict() for v in gold.vote_comparison]


def render_adjudication_jsonl_rows(gold: GoldStandard) -> list[dict[str, Any]]:
    quality_by_id = {q.sample_id: q.to_dict() for q in gold.qualities}
    rows: list[dict[str, Any]] = []
    for adj in gold.adjudications:
        record = adj.to_dict()
        record["quality"] = quality_by_id.get(adj.sample_id, {})
        rows.append(record)
    return rows


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(gold: GoldStandard,
                                probes: Sequence[Mapping[str, Any]],
                                integrity: Mapping[str, Any],
                                upstream_flags: Mapping[str, bool]) -> dict[str, Any]:
    """核验记录：统计、逐条闭环状态、篡改探针、冻结完整性、上游可用性。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "statistics": dict(gold.statistics),
        "coverage": dict(gold.coverage),
        "adjudication_closure": [
            {"sample_id": q.sample_id, "status": q.status,
             "hard_four_ok": q.hard_four_ok, "is_complete": q.is_complete,
             "issues": list(q.issues)}
            for q in gold.qualities
        ],
        "rule_registry": [r.to_dict() for r in gold.rules],
        "label_enum": list(gold.label_enum),
        "freeze_integrity": dict(integrity),
        "tamper_probes": [dict(p) for p in probes],
        "upstream_availability": dict(upstream_flags),
        "config_snapshot": dict(gold.config_snapshot),
        "data_origin": gold.data_origin,
    }


def render_freeze_record(gold: GoldStandard,
                         integrity: Mapping[str, Any],
                         probes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """独立冻结记录：版本、时间戳、指纹、变更日志、完整性与变更检测。"""
    return {
        "version": gold.version,
        "version_id": gold.version_id,
        "frozen_at": gold.frozen_at,
        "frozen_fingerprint": gold.frozen_fingerprint,
        "fingerprint_algorithm": FINGERPRINT_ALGORITHM,
        "item_count": len(gold.gold_records),
        "changelog": [dict(x) for x in gold.changelog],
        "integrity": dict(integrity),
        "tamper_probes": [dict(p) for p in probes],
        "freeze_policy": (
            "冻结后对 gold_records 的任何变更（改标签 / 删条目 / 加条目）"
            "都会改变重算指纹，与冻结指纹比对不一致即判违规"),
    }


def render_markdown(gold: GoldStandard,
                    probes: Sequence[Mapping[str, Any]],
                    integrity: Mapping[str, Any]) -> str:
    """人可读报告：全部数字来自真实复算，不手写任何判定文字。"""
    st = gold.statistics
    cov = gold.coverage
    lines: list[str] = [
        f"# 金标准标注集（步骤 {STEP_NUM} · {SLUG}）",
        "",
        "> 本文件由程序依据录入的两方标注与人工裁决确定性生成；"
        "程序不代写研究判定，不代替人工裁决。",
        "",
        "## 1. 冻结与版本",
        "",
        io.markdown_table(
            ["项目", "值"],
            [["语义化版本", gold.version],
             ["版本标识", gold.version_id],
             ["冻结时间戳(UTC)", gold.frozen_at],
             ["冻结指纹(SHA-256)", gold.frozen_fingerprint],
             ["指纹算法", FINGERPRINT_ALGORITHM],
             ["数据来源", gold.data_origin],
             ["验收标准", spec_of(STEP_NUM).acceptance]]),
        "",
        "## 2. 逐样本覆盖度与裁决统计",
        "",
        io.markdown_table(
            ["指标", "值"],
            [["输入样本数", cov["n_input_samples"]],
             ["金标准条目数", cov["n_gold_items"]],
             ["一致样本数", st["n_agreement_samples"]],
             ["分歧样本数", st["n_dispute_samples"]],
             ["已闭环裁决数", st["n_resolved_disputes"]],
             ["分歧解决率", f"{st['resolution_rate']:.4f}"],
             ["两方一致率", f"{st['agreement_rate']:.4f}"],
             ["覆盖度", f"{cov['coverage_ratio']:.4f}"],
             ["裁决理由长度 p50", f"{st['reason_length_p50']:.1f}"],
             ["裁决理由长度 p90", f"{st['reason_length_p90']:.1f}"]]),
        "",
        "## 3. 标签关系分类分布",
        "",
        io.markdown_table(
            ["关系分类", "条目数"],
            sorted(st["relation_counts"].items())),
        "",
        "## 4. 金标准条目（逐样本）",
        "",
    ]
    lines.append(io.markdown_table(
        list(GOLD_CSV_FIELDS),
        [[r.get(k, "") for k in GOLD_CSV_FIELDS]
         for r in render_gold_csv_rows(gold)]))
    lines.append("")
    lines.append("## 5. 分歧裁决逐条闭环")
    lines.append("")
    if gold.qualities:
        lines.append(io.markdown_table(
            ["样本 ID", "裁决标签", "关系分类", "理由长度", "依据规则存在",
             "裁决人", "有效日期", "硬四项", "闭环状态"],
            [[q.sample_id,
              next((a.adjudicated_label for a in gold.adjudications
                    if a.sample_id == q.sample_id), ""),
              q.relation, q.reason_length, q.rule_ok, q.adjudicator_ok,
              q.date_ok, q.hard_four_ok, q.status]
             for q in gold.qualities]))
    else:
        lines.append("本次无分歧样本。")
    lines.append("")
    lines.append("## 6. 多数投票 / 加权投票对照（不代替人工裁决）")
    lines.append("")
    lines.append(io.markdown_table(
        list(VOTE_CSV_FIELDS),
        [[v.get(k, "") for k in VOTE_CSV_FIELDS]
         for v in render_vote_csv_rows(gold)]))
    lines.append("")
    lines.append("> 投票仅作对照记录：平局不给自动标签，金标准标签始终来自"
                 "人工裁决或两方一致标签。")
    lines.append("")
    lines.append("## 7. 版本变更日志")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "版本", "变更类型", "时间戳", "新指纹"],
        [[c.get("seq", ""), c.get("version", ""), c.get("change_type", ""),
          c.get("timestamp", ""), c.get("new_fingerprint", "")]
         for c in gold.changelog]))
    lines.append("")
    lines.append("## 8. 冻结完整性与变更检测")
    lines.append("")
    lines.append(io.markdown_table(
        ["检查", "值"],
        [["冻结指纹 == 磁盘重算指纹", integrity.get("frozen_equals_recomputed")],
         ["当前集违规判定", integrity.get("current_set_violation")],
         ["重算指纹", integrity.get("recomputed_fingerprint")]]))
    lines.append("")
    lines.append(io.markdown_table(
        ["探针", "检测到违规", "指纹发生变化"],
        [[p.get("mutation", ""), p.get("detected"),
          p.get("fingerprint_changed")] for p in probes]))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. 内嵌确定性自测（不依赖外部文件 / 网络）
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
    """≥40 个确定性用例，含已知参考值与全部 dataclass 往返一致断言。"""
    cases: list[dict[str, Any]] = []

    def local_dataset() -> GoldInput:
        enum = ["relevant", "irrelevant", "partial", "undecidable"]
        rules = [
            Rule("R-INCLUSION-01", "明确满足纳入标准时标注 relevant"),
            Rule("R-EXCLUSION-02", "明确不符时标注 irrelevant"),
            Rule("R-PARTIAL-03", "证据不足时标注 partial"),
            Rule("R-TIE-04", "平局时由裁决人复核裁定"),
            Rule("R-AMBIG-05", "歧义无法消解时标注 undecidable"),
        ]
        weights = {"A": 1.0, "B": 1.0, "C": 0.8, "D": 0.6, "E": 1.2}
        good = Adjudication(
            sample_id="D1", label_a="relevant", label_b="irrelevant",
            adjudicated_label="relevant",
            reason="依据 R-INCLUSION-01 与 R-TIE-04 复核原文，纳入要素齐备，"
                   "故采纳 relevant 并驳回 irrelevant。",
            adjudicator="reviewer_one", adjudication_date="2026-11-12",
            rule_ids=["R-INCLUSION-01", "R-TIE-04"],
            evidence_refs=["evidence/doc.md#sec3"],
        )
        third = Adjudication(
            sample_id="D2", label_a="relevant", label_b="irrelevant",
            adjudicated_label="undecidable",
            reason="依据 R-AMBIG-05 复核原文，指代歧义无法消解，"
                   "采用 undecidable 第三标签。",
            adjudicator="reviewer_two", adjudication_date="2026-11-11",
            rule_ids=["R-AMBIG-05"],
            evidence_refs=["evidence/ambiguity.md#entry1"],
        )
        samples = [
            GoldSample("A1", "relevant", "relevant",
                       [AnnotationVote("A", "relevant"),
                        AnnotationVote("B", "relevant")]),
            GoldSample("A2", "partial", "partial",
                       [AnnotationVote("A", "partial"),
                        AnnotationVote("B", "partial")]),
            GoldSample("D1", "relevant", "irrelevant",
                       [AnnotationVote("A", "relevant"),
                        AnnotationVote("B", "irrelevant"),
                        AnnotationVote("C", "relevant")], good),
            GoldSample("D2", "relevant", "irrelevant",
                       [AnnotationVote("A", "relevant"),
                        AnnotationVote("B", "irrelevant")], third),
        ]
        config = {
            "min_reason_chars": DEFAULT_MIN_REASON_CHARS,
            "min_evidence_refs": DEFAULT_MIN_EVIDENCE_REFS,
            "default_weight": DEFAULT_WEIGHT,
            "date_min": DEFAULT_DATE_MIN,
            "future_tolerance_days": DEFAULT_FUTURE_TOLERANCE_DAYS,
            "version_bump": DEFAULT_VERSION_BUMP,
            "version_start": DEFAULT_VERSION_START,
        }
        return GoldInput(samples=samples, label_enum=enum, rules=rules,
                         weights=weights, reference_date="2026-11-15",
                         config=config, data_origin="UNIT_TEST",
                         previous_freeze=None)

    cfg = {
        "min_reason_chars": DEFAULT_MIN_REASON_CHARS,
        "min_evidence_refs": DEFAULT_MIN_EVIDENCE_REFS,
        "default_weight": DEFAULT_WEIGHT,
        "date_min": DEFAULT_DATE_MIN,
        "future_tolerance_days": DEFAULT_FUTURE_TOLERANCE_DAYS,
        "version_bump": DEFAULT_VERSION_BUMP,
        "version_start": DEFAULT_VERSION_START,
    }
    registry = {
        "R-INCLUSION-01": "纳入", "R-EXCLUSION-02": "排除",
        "R-PARTIAL-03": "部分", "R-TIE-04": "平局", "R-AMBIG-05": "歧义",
    }
    ref = date(2026, 11, 15)
    min_date = date(2000, 1, 1)

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("step_num_literal", STEP_NUM, 51))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_JSON))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("relations_enum_complete",
                       len(VALID_RELATIONS), 4))
    cases.append(_case("version_bumps_enum", len(VERSION_BUMPS), 3))

    # --- 文本规范化 ---
    cases.append(_case("normalize_whitespace_collapse",
                       normalize_whitespace("  a   b\t c "), "a b c"))
    cases.append(_case("fold_unicode_fullwidth",
                       fold_unicode("ＡＢＣ"), "ABC"))
    cases.append(_case("normalize_label_trim",
                       normalize_label("  relevant  "), "relevant"))
    cases.append(_case("validate_label_ok",
                       validate_label_token("  relevant-1 "), "relevant-1"))
    cases.append(_case("validate_label_rejects_space",
                       _expect_raises(lambda: validate_label_token("bad label"),
                                      LabelEnumError), True))
    cases.append(_case("validate_sample_id_ok",
                       validate_sample_id("S-001.2"), "S-001.2"))
    cases.append(_case("validate_sample_id_rejects_space",
                       _expect_raises(lambda: validate_sample_id("bad id"),
                                      InputSchemaError), True))

    # --- 编辑距离（已知参考值） ---
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("gold", "gold"), 0))
    cases.append(_case("levenshtein_insert",
                       levenshtein("gold", "golds"), 1))
    cases.append(_case("levenshtein_empty_left",
                       levenshtein("", "abc"), 3))
    cases.append(_case("nearest_enum_label",
                       nearest_enum_label("relevnt", ["relevant", "irrelevant"]),
                       "relevant"))
    cases.append(_case("nearest_enum_label_empty",
                       nearest_enum_label("x", []), None))

    # --- 分位数（已知参考值） ---
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_quarter",
                       percentile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case("percentile_min",
                       percentile([1, 2, 3, 4], 0.0), 1.0))
    cases.append(_case("percentile_max",
                       percentile([1, 2, 3, 4], 1.0), 4.0))
    cases.append(_case("percentile_single",
                       percentile([7], 0.9), 7.0))
    cases.append(_case("percentile_empty_raises",
                       _expect_raises(lambda: percentile([], 0.5), ValueError),
                       True))

    # --- 语义化版本 ---
    cases.append(_case("semver_parse",
                       parse_semantic_version("2.3.4").to_dict(),
                       {"major": 2, "minor": 3, "patch": 4}))
    cases.append(_case("semver_str",
                       parse_semantic_version("1.0.0").to_str(), "1.0.0"))
    cases.append(_case("semver_bump_patch",
                       bump_version(parse_semantic_version("1.2.3"), "patch").to_str(),
                       "1.2.4"))
    cases.append(_case("semver_bump_minor",
                       bump_version(parse_semantic_version("1.2.3"), "minor").to_str(),
                       "1.3.0"))
    cases.append(_case("semver_bump_major",
                       bump_version(parse_semantic_version("1.2.3"), "major").to_str(),
                       "2.0.0"))
    cases.append(_case("semver_bad_format_raises",
                       _expect_raises(lambda: parse_semantic_version("1.2"),
                                      VersionError), True))
    cases.append(_case("semver_bad_level_raises",
                       _expect_raises(lambda: bump_version(
                           parse_semantic_version("1.0.0"), "other"),
                           VersionError), True))
    cases.append(_case("semver_roundtrip",
                       SemanticVersion.from_dict(
                           parse_semantic_version("3.4.5").to_dict()).to_str(),
                       "3.4.5"))

    # --- 日期校验 ---
    cases.append(_case("date_parse_ok",
                       parse_iso_date("2026-11-15").isoformat(), "2026-11-15"))
    cases.append(_case("date_parse_bad_raises",
                       _expect_raises(lambda: parse_iso_date("2026/11/15"),
                                      InputSchemaError), True))
    cases.append(_case("date_validate_ok",
                       validate_adjudication_date(
                           "2026-11-12", ref, min_date, 1)["ok"], True))
    cases.append(_case("date_validate_bad_format",
                       validate_adjudication_date(
                           "not-a-date", ref, min_date, 1)["ok"], False))
    cases.append(_case("date_validate_bad_calendar",
                       validate_adjudication_date(
                           "2026-13-01", ref, min_date, 1)["ok"], False))
    cases.append(_case("date_validate_too_old",
                       validate_adjudication_date(
                           "1990-01-01", ref, min_date, 1)["ok"], False))
    cases.append(_case("date_validate_future",
                       validate_adjudication_date(
                           "2026-11-20", ref, min_date, 1)["ok"], False))

    # --- 理由可解释性 ---
    long_reason = ("依据 R-INCLUSION-01 与 R-TIE-04 复核原始文本，"
                   "样本摘要明确包含纳入标准所要求的判定要素，"
                   "故采纳 relevant 并驳回 irrelevant。")
    cases.append(_case("reason_long_ok",
                       check_reason_explainability(long_reason, 12)["ok"], True))
    cases.append(_case("reason_empty_bad",
                       check_reason_explainability("", 12)["ok"], False))
    cases.append(_case("reason_short_bad",
                       check_reason_explainability("略", 12)["ok"], False))
    cases.append(_case("reason_repeated_bad",
                       check_reason_explainability("aaaaaaaaaaaaaaaa", 12)["ok"],
                       False))
    cases.append(_case("reason_trivial_marker_bad",
                       check_reason_explainability("N/A N/A N/A", 12)["ok"],
                       False))
    cases.append(_case("reason_length_recorded",
                       check_reason_explainability(long_reason, 12)["length"]
                       == len(normalize_whitespace(long_reason)), True))

    # --- 依据规则存在性 ---
    cases.append(_case("rule_refs_ok",
                       validate_rule_references(["R-TIE-04"], registry)["ok"], True))
    cases.append(_case("rule_refs_missing",
                       validate_rule_references(
                           ["R-TIE-04", "R-GHOST"], registry)["missing"],
                       ["R-GHOST"]))
    cases.append(_case("rule_refs_empty",
                       validate_rule_references([], registry)["ok"], False))
    cases.append(_case("rule_refs_missing_not_ok",
                       validate_rule_references(["R-GHOST"], registry)["ok"],
                       False))

    # --- 标签关系分类 ---
    cases.append(_case("relation_agreement",
                       classify_label_relation("a", "a", "a"),
                       RELATION_AGREEMENT))
    cases.append(_case("relation_adopt_a",
                       classify_label_relation("a", "a", "b"),
                       RELATION_ADOPT_A))
    cases.append(_case("relation_adopt_b",
                       classify_label_relation("b", "a", "b"),
                       RELATION_ADOPT_B))
    cases.append(_case("relation_third",
                       classify_label_relation("c", "a", "b"),
                       RELATION_THIRD))
    cases.append(_case("relation_agreement_mismatch_third",
                       classify_label_relation("b", "a", "a"),
                       RELATION_THIRD))

    # --- 多数投票 ---
    mv1 = majority_vote([AnnotationVote("A", "a"),
                         AnnotationVote("B", "a"),
                         AnnotationVote("C", "b")])
    cases.append(_case("majority_counts", mv1["counts"], {"a": 2, "b": 1}))
    cases.append(_case("majority_winner", mv1["winner"], "a"))
    cases.append(_case("majority_not_tie", mv1["is_tie"], False))
    mv2 = majority_vote([AnnotationVote("A", "a"),
                         AnnotationVote("B", "b")])
    cases.append(_case("majority_tie_no_winner", mv2["winner"], None))
    cases.append(_case("majority_tie_flag", mv2["is_tie"], True))
    cases.append(_case("majority_tie_labels", mv2["tied_labels"], ["a", "b"]))
    cases.append(_case("majority_empty",
                       majority_vote([])["total_votes"], 0))

    # --- 加权投票 ---
    wv1 = weighted_vote(
        [AnnotationVote("A", "a"), AnnotationVote("B", "b"),
         AnnotationVote("C", "a")],
        {"A": 1.0, "B": 1.0, "C": 0.8})
    cases.append(_case("weighted_winner", wv1["winner"], "a"))
    cases.append(_case("weighted_top", wv1["top_weight"], 1.8))
    cases.append(_case("weighted_totals", wv1["weighted_totals"],
                       {"a": 1.8, "b": 1.0}))
    wv2 = weighted_vote(
        [AnnotationVote("A", "a"), AnnotationVote("B", "b"),
         AnnotationVote("C", "b"), AnnotationVote("D", "b")],
        {"A": 1.0, "B": 0.3, "C": 0.3, "D": 0.3})
    mv_same = majority_vote(
        [AnnotationVote("A", "a"), AnnotationVote("B", "b"),
         AnnotationVote("C", "b"), AnnotationVote("D", "b")])
    cases.append(_case("weighted_differs_from_majority_case",
                       wv2["winner"] != mv_same["winner"], True))
    cases.append(_case("weighted_differs_expected",
                       wv2["winner"], "a"))
    cases.append(_case("weighted_default_for_missing",
                       weighted_vote([AnnotationVote("Z", "a")],
                                    {}, 2.5)["top_weight"], 2.5))
    cases.append(_case("weighted_tie_no_winner",
                       weighted_vote([AnnotationVote("A", "a"),
                                      AnnotationVote("B", "b")],
                                     {"A": 1.0, "B": 1.0})["winner"], None))

    # --- 一致率 ---
    cases.append(_case("percent_agreement_value",
                       percent_agreement([("a", "a"), ("a", "b"),
                                          ("b", "b")]), 2.0 / 3.0,
                       tolerance=1e-12))
    cases.append(_case("percent_agreement_empty",
                       percent_agreement([]), 0.0))

    # --- 内容指纹与篡改检测 ---
    recs = [
        GoldRecord("S1", "a", SOURCE_AGREEMENT, RELATION_AGREEMENT,
                   "a", "a", 2, "a", False, "a", False, ""),
        GoldRecord("S2", "b", SOURCE_ADJUDICATION, RELATION_ADOPT_B,
                   "a", "b", 3, "b", False, "b", False, "S2"),
    ]
    fp = content_fingerprint(recs)
    cases.append(_case("fingerprint_len", len(fp), 64))
    cases.append(_case("fingerprint_hex",
                       bool(_HEX64_RE.match(fp)), True))
    cases.append(_case("fingerprint_order_independent",
                       content_fingerprint(list(reversed(recs))), fp))
    edited = [GoldRecord.from_dict(r.to_dict()) for r in recs]
    edited[0].gold_label = "changed"
    cases.append(_case("fingerprint_content_sensitive",
                       content_fingerprint(edited) != fp, True))
    cases.append(_case("detect_no_violation_on_unchanged",
                       detect_freeze_violation(fp, recs)["violation"], False))
    cases.append(_case("detect_violation_on_edited",
                       detect_freeze_violation(fp, edited)["violation"], True))
    cases.append(_case("detect_violation_on_drop",
                       detect_freeze_violation(fp, recs[:-1])["violation"], True))
    cases.append(_case("detect_violation_on_add",
                       detect_freeze_violation(
                           fp, list(recs) + [GoldRecord.from_dict(
                               dict(recs[-1].to_dict(),
                                    sample_id="S3"))])["violation"], True))
    probes = run_tamper_probes(fp, recs)
    cases.append(_case("probe_count", len(probes), 4))
    cases.append(_case("probe_mutations_all_detected",
                       all(p["detected"] for p in probes
                           if p["mutation"] != "unchanged_control"), True))
    cases.append(_case("probe_control_not_detected",
                       next(p["detected"] for p in probes
                            if p["mutation"] == "unchanged_control"), False))

    # --- 版本与变更日志 ---
    ver, log = resolve_version(None, fp, cfg, "2026-11-15T00:00:00+00:00")
    cases.append(_case("version_initial", ver, "1.0.0"))
    cases.append(_case("changelog_initial_len", len(log), 1))
    cases.append(_case("changelog_initial_type",
                       log[0]["change_type"], CHANGE_INITIAL))
    prev = {"version": "1.2.3", "frozen_fingerprint": "0" * 64,
            "changelog": log}
    ver2, log2 = resolve_version(prev, fp, cfg, "2026-11-16T00:00:00+00:00")
    cases.append(_case("version_bumped", ver2, "1.2.4"))
    cases.append(_case("changelog_appended", len(log2), 2))
    cases.append(_case("changelog_revision_type",
                       log2[-1]["change_type"], CHANGE_REVISION))
    prev_same = {"version": "1.2.3", "frozen_fingerprint": fp,
                 "changelog": log}
    ver3, log3 = resolve_version(prev_same, fp, cfg,
                                 "2026-11-16T00:00:00+00:00")
    cases.append(_case("version_noop_unchanged", ver3, "1.2.3"))
    cases.append(_case("changelog_noop_type",
                       log3[-1]["change_type"], CHANGE_NOOP))

    # --- 裁决校验：四项硬判定缺一即不合格 ---
    enum_set = frozenset(["relevant", "irrelevant", "partial", "undecidable"])
    base = Adjudication(
        sample_id="D1", label_a="relevant", label_b="irrelevant",
        adjudicated_label="relevant",
        reason="依据 R-INCLUSION-01 复核原文，纳入要素齐备，故采纳 relevant。",
        adjudicator="reviewer_one", adjudication_date="2026-11-12",
        rule_ids=["R-INCLUSION-01"],
        evidence_refs=["evidence/doc.md#sec3"],
    )
    q_good = validate_adjudication(base, label_enum=enum_set,
                                   rule_registry=registry, reference=ref,
                                   config=cfg)
    cases.append(_case("adjudication_good_complete",
                       q_good.is_complete, True))
    cases.append(_case("adjudication_good_hard_four",
                       q_good.hard_four_ok, True))
    cases.append(_case("adjudication_good_status",
                       q_good.status, STATUS_CLOSED))
    cases.append(_case("adjudication_good_relation",
                       q_good.relation, RELATION_ADOPT_A))
    no_reason = Adjudication.from_dict(dict(base.to_dict(), reason=""))
    q_nr = validate_adjudication(no_reason, label_enum=enum_set,
                                 rule_registry=registry, reference=ref,
                                 config=cfg)
    cases.append(_case("adjudication_missing_reason_rejected",
                       q_nr.is_complete, False))
    cases.append(_case("adjudication_missing_reason_issue",
                       "reason_not_explainable" in q_nr.issues, True))
    no_rule = Adjudication.from_dict(dict(base.to_dict(), rule_ids=[]))
    q_nrule = validate_adjudication(no_rule, label_enum=enum_set,
                                    rule_registry=registry, reference=ref,
                                    config=cfg)
    cases.append(_case("adjudication_missing_rule_rejected",
                       q_nrule.hard_four_ok, False))
    ghost_rule = Adjudication.from_dict(
        dict(base.to_dict(), rule_ids=["R-GHOST"]))
    q_ghost = validate_adjudication(ghost_rule, label_enum=enum_set,
                                    rule_registry=registry, reference=ref,
                                    config=cfg)
    cases.append(_case("adjudication_ghost_rule_rejected",
                       q_ghost.rule_ok, False))
    no_adj = Adjudication.from_dict(dict(base.to_dict(), adjudicator="  "))
    q_noadj = validate_adjudication(no_adj, label_enum=enum_set,
                                    rule_registry=registry, reference=ref,
                                    config=cfg)
    cases.append(_case("adjudication_missing_adjudicator_rejected",
                       q_noadj.is_complete, False))
    bad_date = Adjudication.from_dict(
        dict(base.to_dict(), adjudication_date="2026-13-99"))
    q_baddate = validate_adjudication(bad_date, label_enum=enum_set,
                                      rule_registry=registry, reference=ref,
                                      config=cfg)
    cases.append(_case("adjudication_bad_date_rejected",
                       q_baddate.date_ok, False))
    bad_label = Adjudication.from_dict(
        dict(base.to_dict(), adjudicated_label="ghost_label"))
    q_badlabel = validate_adjudication(bad_label, label_enum=enum_set,
                                       rule_registry=registry, reference=ref,
                                       config=cfg)
    cases.append(_case("adjudication_bad_label_enum_rejected",
                       q_badlabel.label_enum_ok, False))
    no_ev = Adjudication.from_dict(dict(base.to_dict(), evidence_refs=[]))
    q_noev = validate_adjudication(no_ev, label_enum=enum_set,
                                   rule_registry=registry, reference=ref,
                                   config=cfg)
    cases.append(_case("adjudication_missing_evidence_rejected",
                       q_noev.evidence_ok, False))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_annotation_vote",
                       AnnotationVote.from_dict(
                           AnnotationVote("A", "a", 0.7).to_dict()).to_dict(),
                       AnnotationVote("A", "a", 0.7).to_dict()))
    cases.append(_case("roundtrip_rule",
                       Rule.from_dict(Rule("R1", "text").to_dict()).to_dict(),
                       Rule("R1", "text").to_dict()))
    cases.append(_case("roundtrip_adjudication",
                       Adjudication.from_dict(base.to_dict()).to_dict(),
                       base.to_dict()))
    gs = GoldSample("D1", "a", "b",
                    [AnnotationVote("A", "a"), AnnotationVote("B", "b")], base)
    cases.append(_case("roundtrip_gold_sample",
                       GoldSample.from_dict(gs.to_dict()).to_dict(),
                       gs.to_dict()))
    cases.append(_case("roundtrip_adjudication_quality",
                       AdjudicationQuality.from_dict(
                           q_good.to_dict()).to_dict(), q_good.to_dict()))
    vc = VoteComparison("S1", "a", "a", False, "a", False, True, True)
    cases.append(_case("roundtrip_vote_comparison",
                       VoteComparison.from_dict(vc.to_dict()).to_dict(),
                       vc.to_dict()))
    cases.append(_case("roundtrip_gold_record",
                       GoldRecord.from_dict(recs[0].to_dict()).to_dict(),
                       recs[0].to_dict()))
    di = local_dataset()
    cases.append(_case("roundtrip_gold_input",
                       GoldInput.from_dict(di.to_dict()).to_dict(),
                       di.to_dict()))

    # --- 端到端构建 ---
    built = build_gold_standard(di, cfg, frozen_at="2026-11-15T00:00:00+00:00",
                                data_origin="UNIT_TEST")
    cases.append(_case("build_gold_count", len(built.gold_records), 4))
    cases.append(_case("build_coverage_equal",
                       built.coverage["counts_equal"], True))
    cases.append(_case("build_ids_identical",
                       built.coverage["ids_identical"], True))
    cases.append(_case("build_disputes_count",
                       built.statistics["n_dispute_samples"], 2))
    cases.append(_case("build_resolution_rate",
                       built.statistics["resolution_rate"], 1.0))
    cases.append(_case("build_agreement_label",
                       built.gold_records[0].gold_label, "relevant"))
    cases.append(_case("build_dispute_uses_adjudication",
                       built.gold_records[2].gold_label, "relevant"))
    cases.append(_case("build_third_label",
                       built.gold_records[3].relation, RELATION_THIRD))
    cases.append(_case("build_fingerprint_len",
                       len(built.frozen_fingerprint), 64))
    cases.append(_case("build_version_id",
                       built.version_id, "gold-standard-1.0.0"))
    cases.append(_case("build_changelog_len", len(built.changelog), 1))
    cases.append(_case("roundtrip_gold_standard",
                       GoldStandard.from_dict(built.to_dict()).to_dict(),
                       built.to_dict()))

    # 分歧缺裁决必须抛错（缺一即判不合格的构建级阻断）
    broken = local_dataset()
    broken.samples[2].adjudication = None
    cases.append(_case("build_dispute_without_adjudication_raises",
                       _expect_raises(lambda: build_gold_standard(
                           broken, cfg, frozen_at="2026-11-15T00:00:00+00:00",
                           data_origin="UNIT_TEST"), AdjudicationError), True))
    broken2 = local_dataset()
    broken2.samples[2].adjudication.reason = ""
    cases.append(_case("build_bad_adjudication_raises",
                       _expect_raises(lambda: build_gold_standard(
                           broken2, cfg, frozen_at="2026-11-15T00:00:00+00:00",
                           data_origin="UNIT_TEST"), AdjudicationError), True))

    # --- CSV / JSONL 渲染格式（用标准解析器读回字符串，不碰磁盘） ---
    csv_text = render_csv_text(render_gold_csv_rows(built), GOLD_CSV_FIELDS)
    parsed_csv = list(csv.DictReader(StringIO(csv_text)))
    cases.append(_case("csv_header_count",
                       len(list(csv.DictReader(StringIO(csv_text)).fieldnames or [])),
                       len(GOLD_CSV_FIELDS)))
    cases.append(_case("csv_row_count", len(parsed_csv), len(built.gold_records)))
    cases.append(_case("csv_first_id", parsed_csv[0]["sample_id"], "A1"))
    jsonl_text = render_jsonl_text(render_adjudication_jsonl_rows(built))
    jsonl_lines = [json.loads(x) for x in jsonl_text.splitlines() if x.strip()]
    cases.append(_case("jsonl_row_count",
                       len(jsonl_lines), len(built.adjudications)))
    cases.append(_case("jsonl_each_has_quality",
                       all("quality" in x for x in jsonl_lines), True))
    vote_text = render_csv_text(render_vote_csv_rows(built), VOTE_CSV_FIELDS)
    cases.append(_case("vote_csv_row_count",
                       len(list(csv.DictReader(StringIO(vote_text)))),
                       len(built.vote_comparison)))

    # --- Markdown / 核验 / 冻结记录渲染 ---
    report = render_markdown(built, probes, {"frozen_equals_recomputed": True,
                                             "current_set_violation": False,
                                             "recomputed_fingerprint": fp})
    cases.append(_case("markdown_contains_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in report, True))
    cases.append(_case("markdown_contains_version",
                       built.version in report, True))
    cases.append(_case("markdown_contains_fingerprint",
                       built.frozen_fingerprint in report, True))
    cases.append(_case("markdown_contains_origin",
                       "UNIT_TEST" in report, True))
    ver_payload = render_verification_payload(
        built, probes, {"frozen_equals_recomputed": True},
        {"upstream_049": False, "upstream_050": False})
    cases.append(_case("verification_closure_count",
                       len(ver_payload["adjudication_closure"]),
                       len(built.qualities)))
    freeze_payload = render_freeze_record(
        built, {"frozen_equals_recomputed": True}, probes)
    cases.append(_case("freeze_record_version",
                       freeze_payload["version"], built.version))
    cases.append(_case("freeze_record_item_count",
                       freeze_payload["item_count"], len(built.gold_records)))
    st_payload = render_self_test_payload([{"passed": True}, {"passed": False}])
    cases.append(_case("selftest_payload_total", st_payload["total"], 2))
    cases.append(_case("selftest_payload_passed", st_payload["passed"], 1))

    return cases


# ---------------------------------------------------------------------------
# 10. Step 实现
# ---------------------------------------------------------------------------

class Step051(Step):
    SPEC_NUM = 51
    requires_human = True
    description = ("对两方标注分歧逐条校验人工裁决记录，形成带 SHA-256 "
                   "冻结指纹与语义化版本的金标准标注集；程序不代替人工裁决")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.dataset: GoldInput | None = None
        self.gold: GoldStandard | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.integrity: dict[str, Any] = {}
        self.probes: list[dict[str, Any]] = []
        self.upstream_flags: dict[str, bool] = {}

    def _load(self) -> None:
        self.config = effective_config(self.ctx)
        # 可选上游 049/050：存在与否都如实记录，缺失不作失败。
        up49 = self.ctx.upstream(49, optional=True)
        up50 = self.ctx.upstream(50, optional=True)
        self.upstream_flags = {
            "upstream_049_available": up49 is not None,
            "upstream_050_available": up50 is not None,
        }
        self.dataset = load_gold_input(self.ctx, self.config)

    def _build(self) -> None:
        assert self.dataset is not None
        frozen_at = io.utc_now_iso()
        self.gold = build_gold_standard(
            self.dataset, self.config, frozen_at=frozen_at,
            data_origin=self.dataset.data_origin)

    def _verify_freeze(self) -> None:
        """写主产物后从磁盘读回，做冻结前后一致性与变更检测探针。"""
        assert self.gold is not None
        payload = self.store.read_json(ARTIFACT_JSON)
        disk_records = [GoldRecord.from_dict(d)
                        for d in payload["gold_records"]]
        recomputed = content_fingerprint(disk_records)
        frozen = self.gold.frozen_fingerprint
        current = detect_freeze_violation(frozen, disk_records)
        self.probes = run_tamper_probes(frozen, disk_records)
        self.integrity = {
            "frozen_equals_recomputed": (
                recomputed == frozen == payload["frozen_fingerprint"]),
            "recomputed_fingerprint": recomputed,
            "registered_fingerprint": payload["frozen_fingerprint"],
            "current_set_violation": current["violation"],
            "current_set_match": current["match"],
            "probes_all_mutations_detected": all(
                p["detected"] and p["fingerprint_changed"]
                for p in self.probes
                if p["mutation"] != "unchanged_control"),
            "control_not_detected": all(
                not p["detected"] for p in self.probes
                if p["mutation"] == "unchanged_control"),
        }

    def _write(self) -> list[Path]:
        assert self.gold is not None
        assert self.dataset is not None
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        # 主产物：金标准标注集（含冻结指纹，供冻结后重算比对）
        written.append(store.write_json(ARTIFACT_JSON, {
            "step": STEP_NUM,
            "slug": SLUG,
            "spec_duty": spec_of(STEP_NUM).duty,
            "spec_acceptance": spec_of(STEP_NUM).acceptance,
            "generated_at": io.utc_now_iso(),
            **self.gold.to_dict(),
        }))

        # 冻结后立刻做完整性核验（依赖主产物已落盘）
        self._verify_freeze()

        # 结构化备份（纯 GoldStandard.to_dict，供往返一致性断言）
        written.append(store.write_json(ARTIFACT_STRUCTURED,
                                        self.gold.to_dict()))
        # CSV：逐样本金标准 + 投票对照
        written.append(store.write_text(
            ARTIFACT_RECORDS_CSV,
            render_csv_text(render_gold_csv_rows(self.gold), GOLD_CSV_FIELDS)))
        written.append(store.write_text(
            ARTIFACT_VOTES_CSV,
            render_csv_text(render_vote_csv_rows(self.gold), VOTE_CSV_FIELDS)))
        # JSONL：逐分歧裁决明细
        written.append(store.write_text(
            ARTIFACT_ADJUDICATIONS_JSONL,
            render_jsonl_text(render_adjudication_jsonl_rows(self.gold))))
        # Markdown 报告
        written.append(store.write_text(
            ARTIFACT_MD,
            render_markdown(self.gold, self.probes, self.integrity)))
        # 冻结记录（版本 / 时间戳 / 指纹 / 变更日志 / 完整性）
        written.append(store.write_json(
            ARTIFACT_FREEZE,
            render_freeze_record(self.gold, self.integrity, self.probes)))
        # 核验记录
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.gold, self.probes,
                                        self.integrity, self.upstream_flags)))
        # 自测记录
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME,
                                              INPUT_PREVIOUS_FREEZE])
        self._load()
        self._build()
        written = self._write()
        assert self.gold is not None
        st = self.gold.statistics
        return self.ctx.result(
            artifacts=written,
            metrics={
                "gold_items": len(self.gold.gold_records),
                "input_samples": self.gold.samples_count,
                "disputes": st["n_dispute_samples"],
                "resolved_disputes": st["n_resolved_disputes"],
                "resolution_rate": st["resolution_rate"],
                "version": self.gold.version,
                "version_id": self.gold.version_id,
                "frozen_at": self.gold.frozen_at,
                "frozen_fingerprint": self.gold.frozen_fingerprint,
                "freeze_consistent": self.integrity["frozen_equals_recomputed"],
                "tamper_detection_effective":
                    self.integrity["probes_all_mutations_detected"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                **self.upstream_flags,
            },
            note=("金标准标签全部来自两方一致或人工裁决记录；"
                  "多数/加权投票仅作对照，冻结集以 SHA-256 指纹登记并打版本"))

    def _checks(self) -> list[Check]:
        checks: list[Check] = []
        gold = self.gold
        if gold is None:
            return [Check("gold_loaded", False, "金标准未构建")]
        st = gold.statistics
        cov = gold.coverage
        qualities = gold.qualities

        checks.append(Check(
            "gold_items_nonempty", len(gold.gold_records) > 0,
            f"金标准条目 {len(gold.gold_records)} 条", ARTIFACT_JSON))
        checks.append(Check(
            "gold_item_count_equals_input",
            cov["counts_equal"] and cov["n_gold_items"] == len(gold.gold_records),
            f"输入 {cov['n_input_samples']} / 金标准 {cov['n_gold_items']}",
            ARTIFACT_JSON))
        checks.append(Check(
            "every_sample_id_covered",
            cov["ids_identical"] and not cov["missing_ids"]
            and not cov["extra_ids"] and cov["unique_gold_ids"],
            f"ID 集合一致，缺失 {cov['missing_ids']}，多余 {cov['extra_ids']}",
            ARTIFACT_JSON))
        checks.append(Check(
            "agreement_plus_adjudicated_equals_total",
            st["n_agreement_samples"] + st["n_dispute_samples"]
            == st["n_gold_items"],
            f"一致 {st['n_agreement_samples']} + 裁决 "
            f"{st['n_dispute_samples']} = {st['n_gold_items']}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_dispute_has_complete_adjudication",
            all(q.is_complete for q in qualities)
            and len(qualities) == st["n_dispute_samples"],
            f"逐条闭环 {sum(1 for q in qualities if q.is_complete)}"
            f"/{len(qualities)}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_dispute_reason_explainable",
            all(q.reason_ok for q in qualities)
            and all(q.reason_length >= int(self.config["min_reason_chars"])
                    for q in qualities),
            f"理由最短 {st['reason_length_min']} 字，要求 "
            f">= {self.config['min_reason_chars']} 字",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_dispute_rule_refs_exist",
            all(q.rule_ok for q in qualities)
            and all(not q.missing_rule_ids for q in qualities),
            f"依据规则存在性校验 "
            f"{sum(1 for q in qualities if q.rule_ok)}/{len(qualities)}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_dispute_has_adjudicator",
            all(q.adjudicator_ok for q in qualities),
            f"裁决人登记 {sum(1 for q in qualities if q.adjudicator_ok)}"
            f"/{len(qualities)}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_dispute_date_valid",
            all(q.date_ok for q in qualities)
            and all(bool(q.date_normalized) for q in qualities),
            f"有效日期 {sum(1 for q in qualities if q.date_ok)}"
            f"/{len(qualities)}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "adjudication_labels_within_enum",
            all(q.label_enum_ok for q in qualities),
            f"裁决标签枚举合法 "
            f"{sum(1 for q in qualities if q.label_enum_ok)}/{len(qualities)}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "relation_classes_valid",
            all(r.relation in VALID_RELATIONS and r.source in VALID_SOURCES
                for r in gold.gold_records),
            f"关系分类分布 {st['relation_counts']}", ARTIFACT_RECORDS_CSV))
        checks.append(Check(
            "resolution_rate_full",
            st["n_resolved_disputes"] == st["n_dispute_samples"]
            and abs(st["resolution_rate"] - 1.0) < 1e-12,
            f"分歧解决率 {st['resolution_rate']:.4f}", ARTIFACT_VERIFICATION))
        checks.append(Check(
            "version_semantic_format",
            bool(_SEMVER_RE.match(gold.version))
            and gold.version == parse_semantic_version(gold.version).to_str(),
            f"语义化版本 {gold.version}", ARTIFACT_FREEZE))
        checks.append(Check(
            "changelog_nonempty_and_versioned",
            bool(gold.changelog)
            and all(c.get("change_type") in VALID_CHANGE_TYPES
                    and bool(_SEMVER_RE.match(str(c.get("version", ""))))
                    for c in gold.changelog)
            and gold.changelog[-1]["version"] == gold.version,
            f"版本变更日志 {len(gold.changelog)} 条，末条版本 "
            f"{gold.changelog[-1]['version'] if gold.changelog else ''}",
            ARTIFACT_FREEZE))
        checks.append(Check(
            "frozen_fingerprint_present",
            bool(_HEX64_RE.match(gold.frozen_fingerprint))
            and bool(gold.frozen_at),
            f"冻结指纹 {gold.frozen_fingerprint[:12]}…，时间戳 "
            f"{gold.frozen_at}", ARTIFACT_JSON))
        checks.append(Check(
            "frozen_fingerprint_matches_recomputed",
            self.integrity.get("frozen_equals_recomputed", False),
            f"冻结指纹 == 磁盘重算指纹："
            f"{self.integrity.get('recomputed_fingerprint', '')[:12]}…",
            ARTIFACT_JSON))
        checks.append(Check(
            "freeze_integrity_current_no_violation",
            self.integrity.get("current_set_violation", True) is False
            and self.integrity.get("current_set_match", False) is True,
            "冻结集当前内容未触发违规", ARTIFACT_FREEZE))
        checks.append(Check(
            "tamper_detection_effective",
            self.integrity.get("probes_all_mutations_detected", False)
            and self.integrity.get("control_not_detected", False) is True
            and len(self.probes) >= 4,
            f"变更检测探针 {len(self.probes)} 项，三类变更均被判违规",
            ARTIFACT_VERIFICATION))

        # 基于产物内容的真实复算：投票口径与 CSV 行数
        recomputed_ok = True
        for row in gold.gold_records:
            sample = next((s for s in self.dataset.samples
                           if s.sample_id == row.sample_id), None)
            if sample is None:
                recomputed_ok = False
                break
            maj = majority_vote(sample.votes)
            wv = weighted_vote(sample.votes, self.dataset.weights,
                               float(self.config["default_weight"]))
            if (row.majority_label != (maj["winner"] or "")
                    or row.weighted_label != (wv["winner"] or "")
                    or row.majority_is_tie != maj["is_tie"]
                    or row.weighted_is_tie != wv["is_tie"]):
                recomputed_ok = False
                break
        checks.append(Check(
            "vote_results_recomputable", recomputed_ok,
            "多数/加权投票结果可从输入逐条重算复现", ARTIFACT_VOTES_CSV))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_RECORDS_CSV))
        except (FileNotFoundError, OSError, ValueError):
            csv_rows = []
        checks.append(Check(
            "csv_row_count_matches",
            len(csv_rows) == len(gold.gold_records),
            f"CSV 行数 {len(csv_rows)} / 金标准条目 "
            f"{len(gold.gold_records)}", ARTIFACT_RECORDS_CSV))
        try:
            jsonl_rows = io.read_jsonl(
                self.store.resolve(ARTIFACT_ADJUDICATIONS_JSONL))
        except (FileNotFoundError, OSError, ValueError):
            jsonl_rows = []
        checks.append(Check(
            "jsonl_row_count_matches",
            len(jsonl_rows) == len(gold.adjudications),
            f"JSONL 行数 {len(jsonl_rows)} / 裁决 "
            f"{len(gold.adjudications)}", ARTIFACT_ADJUDICATIONS_JSONL))
        try:
            structured = self.store.read_json(ARTIFACT_STRUCTURED)
            roundtrip_ok = (GoldStandard.from_dict(structured).to_dict()
                            == structured)
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip", roundtrip_ok,
            "结构化 JSON 反序列化后与写入内容一致", ARTIFACT_STRUCTURED))
        try:
            report_text = self.store.read_text(ARTIFACT_MD)
        except (FileNotFoundError, OSError):
            report_text = ""
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text
            and gold.frozen_fingerprint in report_text,
            "Markdown 回写验收标准与冻结指纹", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and gold.data_origin in report_text,
            f"报告声明数据来源 {gold.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step051


# ---------------------------------------------------------------------------
# 11. 独立 CLI
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 051 gold_standard：分歧裁决校验与金标准冻结")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测")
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
        ctx = context_for(STEP_NUM, mode="selftest")
        result = STEP_CLASS(ctx).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
