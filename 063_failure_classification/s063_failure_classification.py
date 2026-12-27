# -*- coding: utf-8 -*-
"""步骤 063/100 · failure_classification（失败案例分类统计）。

规格（来自项目根 steps_data.py，本模块不复制一份"看起来一样"的假规格）：
    职责  : 失败案例分类统计
    输入  : 062（失败案例库，上游步骤产物）
    输出  : 失败类型分布表
    产物  : outputs/063_failure_distribution.csv
    验收  : 分类体系先定义后归类；每类有计数与代表案例

本模块做的是一件真实、有限、可复算的软件工作：把"失败案例集合"按一套
**先于归类动作冻结**的分类体系，逐条用可解释规则归入恰好一个类别，再对
每个类别统计真实计数、占比、按确定性规则选出的代表案例，并计算分布的
Shannon 熵与集中度。整个过程的每一步都落盘为可复算的结构化产物。

核心不变式（全部由程序校验，不靠人工声明）：

1. 分类体系先定义后归类。体系里每个类别都带 category_id / name /
   decision_rule（判定规则）/ boundary（边界）/ defined_at（定义时间）/
   priority（多命中消歧优先级）。体系冻结时间必须**严格早于**每一条案例的
   归类时间戳（observed_at），否则抛 ChronologyError 拦截，不产出任何分布。
2. 冻结指纹。体系定义完成后计算 SHA-256 指纹并写入体系定义文件、逐条归类
   明细；归类前后各校验一次指纹，防止归类期间体系被改动（FrozenSchemeError）。
3. 悬空类别 ID 拦截。归类结果里的 assigned_category_id / matched_ids，以及
   案例自带的 claimed_category_id，必须全部存在于冻结体系的 ID 集合中；
   出现体系外 ID 立即抛 DanglingCategoryError 拦截。
4. 可解释规则引擎。逐条案例对全部叶子类判定规则求值，命中证据记录到
   field / term / mode / snippet；多命中与零命中都显式列出（不静默吞掉）。
   多命中按 (priority, category_id) 确定性消歧，恰好归入一类；零命中（未归类）
   按验收标准判不合格，由 enforce_full_classification 拦截。禁止任何随机选取。
5. 每类有计数与代表案例。分布表覆盖体系里**全部**叶子类，包括计数为 0 的
   空类（显式列出 0）；计数与占比来自逐条归类明细的真实统计；代表案例按
   确定性规则（most_severe / earliest / highest_information）选取，带完整
   tie-break key，重算结果必须一致。
6. 守恒。各类计数之和必须等于失败案例总数（ConservationError 拦截破坏）。
7. 双层结构（可选）。类别可带 parent_id 形成大类 / 子类；大类仅作聚合层，
   不直接接收案例；叶子类是唯一归类目标。另产出大类聚合统计。

本模块明确不做、也绝不伪装做的事：
    * 不替研究者编造分类体系；体系必须来自输入材料并被校验、冻结。
    * 不写死任何类别计数、占比、熵值或代表案例；全部由输入案例实时计算。
    * 不把"关键词命中"说成"根因已查明"；命中证据只是可解释的归类依据。
    * 不用随机数挑选代表案例；所有选择都是确定性、可复算的。
    * 不把缺输入兜底成合成结果：缺输入时由框架抛 EvidenceError 阻塞。
    * 不把上游 062 缺失当作失败；只如实登记来源可用 / 不可用。
    * 自检（selftest）模式的材料明确标注 SYNTHETIC，其产物不是科研证据。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；
文本规范化、时间戳解析、SHA-256 冻结、规则求值、熵与集中度、CSV/JSON/JSONL/
Markdown 渲染、内嵌自测全部在本文件内真实实现。可直接单跑：

    python 063_failure_classification/s063_failure_classification.py --self-test
    python 063_failure_classification/s063_failure_classification.py --selftest
    python -m research_agent run 063 --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io as _sio
import json
import math
import re
import sys
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（063_failure_classification/），不是 Python 包。
# 加入项目根，使 `python 063_failure_classification/s063_*.py --self-test`
# 独立运行时仍能导入 research_agent 框架。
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
# 0. 常量、正则与方法学默认参数
#    方法学默认参数允许被 ctx.config_value() 覆盖（见 effective_config）。
# ---------------------------------------------------------------------------

STEP_NUM = 63
SLUG = "failure_classification"

# 主产物名必须等于 spec_of(63).artifact_rel；此处用字面量并在自测里与规格比对。
ARTIFACT_CSV = "063_failure_distribution.csv"
ARTIFACT_JSON = "063_failure_distribution.json"
ARTIFACT_DETAIL = "063_classification_detail.jsonl"
ARTIFACT_TAXONOMY = "063_taxonomy_definition.json"
ARTIFACT_MD = "063_failure_distribution.md"
ARTIFACT_VERIFICATION = "063_verification.json"
ARTIFACT_SELFTEST = "063_self_test.json"
ARTIFACT_PARENT = "063_parent_aggregation.json"

INPUT_NAME = "063_input"
UPSTREAM_STEP = 62
UPSTREAM_ARTIFACT = "outputs/062_failure_cases.jsonl"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 代表案例选取策略（全部确定性，禁止随机）。
REPRESENTATIVE_STRATEGIES = ("most_severe", "earliest", "highest_information")
DEFAULT_REPRESENTATIVE_STRATEGY = "most_severe"
DEFAULT_MAX_EVIDENCE_TERMS = 6

# 严重度到序数的映射（贴合上游 062 的 low/medium/high/critical 枚举）。
SEVERITY_LEVELS = ("low", "medium", "high", "critical")
SEVERITY_RANK: dict[str, int] = {
    "low": 1, "medium": 2, "high": 3, "critical": 4,
}

# 规则引擎允许的算子与匹配模式。
RULE_OPERATORS = ("any", "all")
RULE_MATCH_MODES = ("substring", "token")
DEFAULT_CASE_FIELDS = ("input", "expected", "actual", "description")

# CSV 主产物字段。count 与 proportion 可被标准 csv 解析器读回并复算守恒。
CSV_FIELDS = (
    "category_id",
    "name",
    "parent_id",
    "count",
    "proportion",
    "representative_case_id",
    "representative_rule",
    "entropy_contribution",
)

# JSONL 逐条归类明细字段。
DETAIL_FIELDS = (
    "case_id",
    "assigned_category_id",
    "matched_ids",
    "hit_evidence",
    "reason",
    "multi_match",
    "zero_match",
    "classified_at",
    "scheme_fingerprint",
)

# 编译期正则：文本规范化用。
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_WS_RE = re.compile(r"\s+", re.UNICODE)
_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.\-]*$")
_TZ_SUFFIX_RE = re.compile(r"(Z|\+00:00)$", re.IGNORECASE)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规 / 时序不合规 / 程序状态错误"
# ---------------------------------------------------------------------------


class TaxonomySchemaError(ValueError):
    """分类体系定义不合法（缺字段、ID 重复、悬空 parent、层级过深、规则为空）。"""


class FrozenSchemeError(ValueError):
    """冻结指纹不一致：归类期间体系被改动，或指纹被外部篡改。"""


class ChronologyError(ValueError):
    """体系定义时间未严格早于全部归类时间戳，违反"先定义后归类"。"""


class DanglingCategoryError(ValueError):
    """归类使用了体系中不存在的类别 ID（悬空引用），必须拦截。"""


class ClassificationError(ValueError):
    """归类过程异常：零命中未归类、未知算子、未知代表策略。"""


class CaseSchemaError(ValueError):
    """失败案例不符合 schema（缺必填字段、严重度非法、case_id 重复）。"""


class TimestampError(ValueError):
    """时间戳字符串无法解析为可比较的 UTC 时间。"""


class ConservationError(ValueError):
    """各类计数之和不等于失败案例总数，守恒被破坏。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Category:
    """分类体系中的一个类别定义。

    顶层大类 is_leaf=False，仅作聚合层；叶子类 is_leaf=True，是唯一可接收
    案例的归类目标。decision_rule 是结构化判定规则字典，含 operator /
    fields / terms / case_sensitive / match_mode 五个键。
    """

    category_id: str
    name: str
    parent_id: str = ""
    is_leaf: bool = True
    decision_rule: dict[str, Any] = field(default_factory=dict)
    boundary: str = ""
    defined_at: str = ""
    priority: int = 100

    def to_dict(self) -> dict[str, Any]:
        """序列化为可 JSON 往返的字典；decision_rule 规范化为固定五键。"""
        rule = self.decision_rule
        return {
            "category_id": self.category_id,
            "name": self.name,
            "parent_id": self.parent_id,
            "is_leaf": bool(self.is_leaf),
            "decision_rule": {
                "operator": str(rule.get("operator", "any")),
                "fields": [str(x) for x in (rule.get("fields") or [])],
                "terms": [str(x) for x in (rule.get("terms") or [])],
                "case_sensitive": bool(rule.get("case_sensitive", False)),
                "match_mode": str(rule.get("match_mode", "substring")),
            },
            "boundary": self.boundary,
            "defined_at": self.defined_at,
            "priority": int(self.priority),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Category":
        """从字典重建；缺 category_id 或规则结构不合法时抛领域异常。"""
        cid = str(d.get("category_id", "") or "").strip()
        if not cid:
            raise TaxonomySchemaError("类别缺 category_id")
        if not _ID_RE.match(cid):
            raise TaxonomySchemaError(f"category_id 含非法字符 {cid!r}")
        name = str(d.get("name", "") or "").strip()
        if not name:
            raise TaxonomySchemaError(f"类别 {cid} 缺 name")
        raw_rule = d.get("decision_rule") or {}
        if not isinstance(raw_rule, Mapping):
            raise TaxonomySchemaError(f"类别 {cid} 的 decision_rule 必须是对象")
        rule = {
            "operator": str(raw_rule.get("operator", "any")),
            "fields": [str(x) for x in (raw_rule.get("fields") or [])],
            "terms": [str(x) for x in (raw_rule.get("terms") or [])],
            "case_sensitive": bool(raw_rule.get("case_sensitive", False)),
            "match_mode": str(raw_rule.get("match_mode", "substring")),
        }
        return cls(
            category_id=cid,
            name=name,
            parent_id=str(d.get("parent_id", "") or "").strip(),
            is_leaf=bool(d.get("is_leaf", True)),
            decision_rule=rule,
            boundary=str(d.get("boundary", "") or ""),
            defined_at=str(d.get("defined_at", "") or ""),
            priority=int(d.get("priority", 100)),
        )


@dataclass
class Taxonomy:
    """一套完整的、可冻结的分类体系定义。

    categories 保持输入定义顺序（分布表顺序与之对应，含空类）。
    frozen_fingerprint 由 taxonomy_fingerprint() 依据 canonical_payload()
    计算；canonical_payload() 排除该字段自身，避免自引用循环。
    """

    version: str = ""
    defined_at: str = ""
    note: str = ""
    categories: list[Category] = field(default_factory=list)
    frozen_fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "defined_at": self.defined_at,
            "note": self.note,
            "categories": [c.to_dict() for c in self.categories],
            "frozen_fingerprint": self.frozen_fingerprint,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Taxonomy":
        raw_cats = d.get("categories") or []
        if not isinstance(raw_cats, (list, tuple)):
            raise TaxonomySchemaError("taxonomy.categories 必须是列表")
        return cls(
            version=str(d.get("version", "") or ""),
            defined_at=str(d.get("defined_at", "") or ""),
            note=str(d.get("note", "") or ""),
            categories=[Category.from_dict(c) for c in raw_cats],
            frozen_fingerprint=str(d.get("frozen_fingerprint", "") or ""),
        )

    def canonical_payload(self) -> dict[str, Any]:
        """冻结指纹的输入：完整定义去掉自身指纹字段。"""
        payload = self.to_dict()
        payload.pop("frozen_fingerprint", None)
        return payload

    def category_ids(self) -> list[str]:
        """体系中全部类别 ID（含大类与叶子类）。"""
        return [c.category_id for c in self.categories]

    def leaf_categories(self) -> list[Category]:
        """全部叶子类（唯一可接收案例的归类目标），保持定义顺序。"""
        return [c for c in self.categories if c.is_leaf]

    def leaf_ids(self) -> list[str]:
        return [c.category_id for c in self.leaf_categories()]

    def by_id(self) -> dict[str, Category]:
        return {c.category_id: c for c in self.categories}


@dataclass
class FailureCase:
    """一条待归类的失败案例。

    字段贴合上游 062 的"输入 / 期望 / 实际 / 环境引用"四要素，并额外携带
    observed_at（归类时间戳）、severity、description（可匹配文本）与
    claimed_category_id（可选的预填类别，用于悬空引用检测）。
    """

    case_id: str
    input: str
    expected: str
    actual: str
    env_ref: str
    severity: str = "medium"
    observed_at: str = ""
    description: str = ""
    claimed_category_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "input": self.input,
            "expected": self.expected,
            "actual": self.actual,
            "env_ref": self.env_ref,
            "severity": self.severity,
            "observed_at": self.observed_at,
            "description": self.description,
            "claimed_category_id": self.claimed_category_id,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "FailureCase":
        required = ("case_id", "input", "expected", "actual", "env_ref")
        missing = [f for f in required
                   if not str(d.get(f, "") or "").strip()]
        if missing:
            raise CaseSchemaError(f"失败案例缺必填字段 {missing}")
        sev = str(d.get("severity", "medium") or "medium").strip().lower()
        if sev not in SEVERITY_LEVELS:
            raise CaseSchemaError(f"severity {sev!r} 不在 {list(SEVERITY_LEVELS)}")
        return cls(
            case_id=str(d["case_id"]).strip(),
            input=str(d["input"]),
            expected=str(d["expected"]),
            actual=str(d["actual"]),
            env_ref=str(d["env_ref"]),
            severity=sev,
            observed_at=str(d.get("observed_at", "") or ""),
            description=str(d.get("description", "") or ""),
            claimed_category_id=str(d.get("claimed_category_id", "") or ""),
        )


@dataclass
class ClassificationRecord:
    """一条案例的归类明细：归类结果、命中证据、理由、时序与冻结指纹。"""

    case_id: str
    assigned_category_id: str
    matched_ids: list[str] = field(default_factory=list)
    hit_evidence: list[dict[str, Any]] = field(default_factory=list)
    reason: str = ""
    multi_match: bool = False
    zero_match: bool = False
    classified_at: str = ""
    scheme_fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "assigned_category_id": self.assigned_category_id,
            "matched_ids": list(self.matched_ids),
            "hit_evidence": [dict(e) for e in self.hit_evidence],
            "reason": self.reason,
            "multi_match": bool(self.multi_match),
            "zero_match": bool(self.zero_match),
            "classified_at": self.classified_at,
            "scheme_fingerprint": self.scheme_fingerprint,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ClassificationRecord":
        return cls(
            case_id=str(d.get("case_id", "") or ""),
            assigned_category_id=str(d.get("assigned_category_id", "") or ""),
            matched_ids=[str(x) for x in (d.get("matched_ids") or [])],
            hit_evidence=[dict(e) for e in (d.get("hit_evidence") or [])],
            reason=str(d.get("reason", "") or ""),
            multi_match=bool(d.get("multi_match", False)),
            zero_match=bool(d.get("zero_match", False)),
            classified_at=str(d.get("classified_at", "") or ""),
            scheme_fingerprint=str(d.get("scheme_fingerprint", "") or ""),
        )


@dataclass
class CategoryStat:
    """单个叶子类的统计结果：真实计数、占比、确定性代表案例、熵贡献。"""

    category_id: str
    name: str
    parent_id: str
    count: int
    proportion: float
    representative_case_id: str
    representative_rule: str
    entropy_contribution: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "category_id": self.category_id,
            "name": self.name,
            "parent_id": self.parent_id,
            "count": int(self.count),
            "proportion": float(self.proportion),
            "representative_case_id": self.representative_case_id,
            "representative_rule": self.representative_rule,
            "entropy_contribution": float(self.entropy_contribution),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CategoryStat":
        return cls(
            category_id=str(d.get("category_id", "") or ""),
            name=str(d.get("name", "") or ""),
            parent_id=str(d.get("parent_id", "") or ""),
            count=int(d.get("count", 0)),
            proportion=float(d.get("proportion", 0.0)),
            representative_case_id=str(d.get("representative_case_id", "") or ""),
            representative_rule=str(d.get("representative_rule", "") or ""),
            entropy_contribution=float(d.get("entropy_contribution", 0.0)),
        )


@dataclass
class Distribution:
    """整步分布汇总：逐类统计 + 守恒量 + Shannon 熵 / 集中度指标。"""

    stats: list[CategoryStat] = field(default_factory=list)
    total_cases: int = 0
    classified_cases: int = 0
    shannon_entropy: float = 0.0
    normalized_entropy: float = 0.0
    herfindahl_index: float = 0.0
    gini: float = 0.0
    top1_share: float = 0.0
    category_count: int = 0
    empty_category_count: int = 0
    representative_strategy: str = DEFAULT_REPRESENTATIVE_STRATEGY

    def to_dict(self) -> dict[str, Any]:
        return {
            "stats": [s.to_dict() for s in self.stats],
            "total_cases": int(self.total_cases),
            "classified_cases": int(self.classified_cases),
            "shannon_entropy": float(self.shannon_entropy),
            "normalized_entropy": float(self.normalized_entropy),
            "herfindahl_index": float(self.herfindahl_index),
            "gini": float(self.gini),
            "top1_share": float(self.top1_share),
            "category_count": int(self.category_count),
            "empty_category_count": int(self.empty_category_count),
            "representative_strategy": self.representative_strategy,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Distribution":
        return cls(
            stats=[CategoryStat.from_dict(s) for s in (d.get("stats") or [])],
            total_cases=int(d.get("total_cases", 0)),
            classified_cases=int(d.get("classified_cases", 0)),
            shannon_entropy=float(d.get("shannon_entropy", 0.0)),
            normalized_entropy=float(d.get("normalized_entropy", 0.0)),
            herfindahl_index=float(d.get("herfindahl_index", 0.0)),
            gini=float(d.get("gini", 0.0)),
            top1_share=float(d.get("top1_share", 0.0)),
            category_count=int(d.get("category_count", 0)),
            empty_category_count=int(d.get("empty_category_count", 0)),
            representative_strategy=str(
                d.get("representative_strategy", DEFAULT_REPRESENTATIVE_STRATEGY)),
        )


# ---------------------------------------------------------------------------
# 3. 基础工具：文本规范化、分词、时间戳、JSON、SHA-256、编辑距离
#    全部在本文件内实现，不依赖第三方包。
# ---------------------------------------------------------------------------


def normalize_text(text: Any) -> str:
    """NFKC 折叠 + 小写 + 标点转空格 + 空白折叠，得到稳定的可匹配文本。"""
    raw = unicodedata.normalize("NFKC", str(text or ""))
    raw = raw.lower()
    raw = _PUNCT_RE.sub(" ", raw)
    return " ".join(raw.split())


def tokenize(text: Any) -> list[str]:
    """把规范化文本切成词元：英文按空白成词，CJK 逐字切分。"""
    norm = normalize_text(text)
    tokens: list[str] = []
    buf: list[str] = []
    for ch in norm:
        if _CJK_RE.match(ch):
            if buf:
                tokens.append("".join(buf))
                buf = []
            tokens.append(ch)
        elif ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


def parse_timestamp(value: Any) -> datetime:
    """把多种 ISO / 日期字符串解析为带 UTC 时区的 datetime，便于严格比较。"""
    text = str(value or "").strip()
    if not text:
        raise TimestampError("时间戳为空")
    candidate = text
    if _TZ_SUFFIX_RE.search(candidate):
        candidate = _TZ_SUFFIX_RE.sub("+00:00", candidate)
    parsed: datetime | None = None
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        parsed = None
    if parsed is None:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                parsed = None
    if parsed is None:
        raise TimestampError(f"无法解析时间戳 {text!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def timestamp_key(value: Any) -> float:
    """时间戳的可比较数值键（UTC epoch 秒）。"""
    return parse_timestamp(value).timestamp()


def timestamp_strictly_before(earlier: Any, later: Any) -> bool:
    """严格早于：相等不算早于，用于"先定义后归类"的时序判定。"""
    return timestamp_key(earlier) < timestamp_key(later)


def canonical_json(obj: Any) -> str:
    """确定性 JSON 串：固定键序、紧凑分隔、非 ASCII 不转义。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_hex(text: str) -> str:
    """对 UTF-8 文本求 SHA-256 十六进制摘要。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """经典动态规划编辑距离（仅用于自测的已知参考值验证）。"""
    a, b = str(left), str(right)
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


def severity_rank(case: FailureCase) -> int:
    """严重度序数；未知严重度取 0（from_dict 已拦截非法值）。"""
    return SEVERITY_RANK.get(case.severity.strip().lower(), 0)


def case_text_fields(case: FailureCase) -> dict[str, str]:
    """规则匹配可检索的字段集合（贴合上游 062 的四要素 + 描述）。"""
    return {
        "input": case.input,
        "expected": case.expected,
        "actual": case.actual,
        "description": case.description,
    }


def information_content(case: FailureCase) -> int:
    """案例信息量：全部可匹配字段合并后的唯一词元数（确定性、真计算）。"""
    blob = " ".join(case_text_fields(case).values())
    return len(set(tokenize(blob)))


# ---------------------------------------------------------------------------
# 4. 分类体系：校验、冻结、时序、悬空
# ---------------------------------------------------------------------------


def taxonomy_fingerprint(taxonomy: Taxonomy) -> str:
    """依据规范化定义计算冻结指纹（排除指纹字段自身）。"""
    return sha256_hex(canonical_json(taxonomy.canonical_payload()))


def freeze_taxonomy(taxonomy: Taxonomy) -> Taxonomy:
    """冻结体系：计算并写入 SHA-256 指纹，返回同一对象。"""
    taxonomy.frozen_fingerprint = taxonomy_fingerprint(taxonomy)
    return taxonomy


def verify_frozen_fingerprint(taxonomy: Taxonomy) -> bool:
    """重算指纹并与冻结值比对；不一致即抛 FrozenSchemeError。"""
    expected = taxonomy_fingerprint(taxonomy)
    if not taxonomy.frozen_fingerprint:
        raise FrozenSchemeError("体系尚未冻结，不得开始归类")
    if taxonomy.frozen_fingerprint != expected:
        raise FrozenSchemeError("体系冻结指纹不一致，归类期间定义被改动")
    return True


def validate_taxonomy(taxonomy: Taxonomy) -> bool:
    """校验体系定义的结构合法性：ID、名称、规则、边界时序、层级、无环。"""
    if not taxonomy.categories:
        raise TaxonomySchemaError("分类体系为空，无法归类")
    if not str(taxonomy.defined_at).strip():
        raise TaxonomySchemaError("体系缺 defined_at（定义时间）")
    scheme_dt = parse_timestamp(taxonomy.defined_at)
    seen: set[str] = set()
    for cat in taxonomy.categories:
        if cat.category_id in seen:
            raise TaxonomySchemaError(f"category_id 重复 {cat.category_id}")
        seen.add(cat.category_id)
        cat_dt = parse_timestamp(cat.defined_at)
        if cat_dt > scheme_dt:
            raise TaxonomySchemaError(
                f"类别 {cat.category_id} 定义时间晚于体系定义时间")
        if cat.is_leaf:
            rule = cat.decision_rule
            terms = [str(t).strip() for t in (rule.get("terms") or [])
                     if str(t).strip()]
            if not terms:
                raise TaxonomySchemaError(
                    f"叶子类 {cat.category_id} 判定规则 terms 为空")
            if rule.get("operator") not in RULE_OPERATORS:
                raise TaxonomySchemaError(
                    f"叶子类 {cat.category_id} 未知 operator {rule.get('operator')!r}")
            if rule.get("match_mode") not in RULE_MATCH_MODES:
                raise TaxonomySchemaError(
                    f"叶子类 {cat.category_id} 未知 match_mode")
    by_id = taxonomy.by_id()
    for cat in taxonomy.categories:
        pid = cat.parent_id.strip()
        if not pid:
            continue
        parent = by_id.get(pid)
        if parent is None:
            raise TaxonomySchemaError(f"类别 {cat.category_id} 悬空 parent_id {pid}")
        if parent.is_leaf:
            raise TaxonomySchemaError(
                f"类别 {cat.category_id} 的父节点 {pid} 是叶子类，层级不合法")
        if parent.parent_id.strip():
            raise TaxonomySchemaError(
                f"类别 {cat.category_id} 层级深度超过 2（大类 / 子类）")
        if pid == cat.category_id:
            raise TaxonomySchemaError(f"类别 {cat.category_id} 自环 parent_id")
    # 无环检查：沿 parent 链向上，任何重复访问即成环。
    for cat in taxonomy.categories:
        visited: set[str] = set()
        cur: Category | None = cat
        while cur is not None and cur.parent_id.strip():
            if cur.category_id in visited:
                raise TaxonomySchemaError(f"parent 链成环于 {cur.category_id}")
            visited.add(cur.category_id)
            cur = by_id.get(cur.parent_id)
    if not taxonomy.leaf_categories():
        raise TaxonomySchemaError("体系没有任何叶子类，无法接收案例")
    return True


def validate_chronology(taxonomy: Taxonomy,
                        cases: Sequence[FailureCase]) -> bool:
    """体系定义时间必须严格早于每条案例的归类时间戳（observed_at）。"""
    defined = taxonomy.defined_at
    for case in cases:
        if not timestamp_strictly_before(defined, case.observed_at):
            raise ChronologyError(
                f"体系定义时间 {defined} 未严格早于案例 {case.case_id} "
                f"的归类时间戳 {case.observed_at}，违反先定义后归类")
    return True


def validate_no_dangling(records: Sequence[ClassificationRecord],
                         taxonomy: Taxonomy,
                         cases: Sequence[FailureCase]) -> bool:
    """归类使用的全部类别 ID 必须存在于冻结体系；悬空引用即拦截。"""
    valid = set(taxonomy.category_ids())
    for rec in records:
        if rec.assigned_category_id and rec.assigned_category_id not in valid:
            raise DanglingCategoryError(
                f"案例 {rec.case_id} 归入体系外 ID {rec.assigned_category_id}")
        for mid in rec.matched_ids:
            if mid not in valid:
                raise DanglingCategoryError(
                    f"案例 {rec.case_id} 命中体系外 ID {mid}")
    for case in cases:
        claimed = case.claimed_category_id.strip()
        if claimed and claimed not in valid:
            raise DanglingCategoryError(
                f"案例 {case.case_id} 预填体系外 ID {claimed}")
    return True


def enforce_full_classification(records: Sequence[ClassificationRecord],
                                zero_hit_ids: Sequence[str]) -> bool:
    """零命中 / 未归类即判不合格：存在任何未归类案例就抛异常拦截。"""
    unclassified = [r.case_id for r in records
                    if not r.assigned_category_id]
    if unclassified or list(zero_hit_ids):
        offenders = sorted(set(list(unclassified) + list(zero_hit_ids)))
        raise ClassificationError(
            f"存在未归类案例 {offenders}，按验收标准判不合格")
    return True


# ---------------------------------------------------------------------------
# 5. 可解释归类规则引擎
# ---------------------------------------------------------------------------


def match_rule(case: FailureCase, category: Category) -> list[dict[str, Any]]:
    """对单个类别求值判定规则，返回命中证据列表（空表示不命中）。

    证据含 field / term / mode / snippet，使归类理由可人工复核。
    operator=any 表示任一项命中即该类命中；operator=all 要求每个 term 都命中。
    """
    rule = category.decision_rule
    terms = [str(t) for t in (rule.get("terms") or []) if str(t).strip()]
    fields = [str(f) for f in (rule.get("fields") or [])
              if str(f).strip()] or list(DEFAULT_CASE_FIELDS)
    operator = str(rule.get("operator", "any"))
    mode = str(rule.get("match_mode", "substring"))
    sensitive = bool(rule.get("case_sensitive", False))
    if operator not in RULE_OPERATORS:
        raise ClassificationError(f"未知 operator {operator!r}")
    if mode not in RULE_MATCH_MODES:
        raise ClassificationError(f"未知 match_mode {mode!r}")
    blobs = case_text_fields(case)
    token_set = set(tokenize(" ".join(blobs.values())))
    evidence: list[dict[str, Any]] = []
    for fld in fields:
        text = blobs.get(fld, "")
        hay = text if sensitive else text.lower()
        for term in terms:
            needle = term if sensitive else term.lower()
            if not needle:
                continue
            if mode == "token":
                hit = needle in token_set
                pos = hay.find(needle)
            else:
                pos = hay.find(needle)
                hit = pos >= 0
            if not hit:
                continue
            start = max(0, pos) if pos >= 0 else 0
            snippet = hay[start:start + len(needle) + 8]
            evidence.append({
                "field": fld,
                "term": term,
                "mode": mode,
                "snippet": snippet,
            })
    if operator == "all":
        hit_terms = {e["term"] for e in evidence}
        if not all(t in hit_terms for t in terms):
            return []
    elif not evidence:
        return []
    return evidence


def evaluate_case(case: FailureCase,
                  taxonomy: Taxonomy) -> list[tuple[Category, list[dict[str, Any]]]]:
    """逐条案例对全部叶子类求值，返回 (类别, 证据) 列表，按确定性顺序排序。"""
    matches: list[tuple[Category, list[dict[str, Any]]]] = []
    for cat in taxonomy.leaf_categories():
        ev = match_rule(case, cat)
        if ev:
            matches.append((cat, ev))
    matches.sort(key=lambda pair: (pair[0].priority, pair[0].category_id))
    return matches


def resolve_assignment(
        matches: Sequence[tuple[Category, list[dict[str, Any]]]]) -> str:
    """多命中按 (priority, category_id) 确定性消歧；零命中返回空串。"""
    if not matches:
        return ""
    return matches[0][0].category_id


def build_reason(case: FailureCase,
                 matches: Sequence[tuple[Category, list[dict[str, Any]]]],
                 assigned: str) -> str:
    """生成逐条归类理由文本：唯一命中 / 多命中消歧 / 零命中都显式说明。"""
    def evidence_brief(ev: Sequence[Mapping[str, Any]]) -> str:
        parts = [f"{e.get('field', '')}:{e.get('term', '')}" for e in ev[:4]]
        return "、".join(parts) if parts else "无"

    if not matches:
        return (f"案例 {case.case_id} 未命中任何叶子类判定规则（零命中）；"
                f"按验收标准属于未归类，判不合格")
    if len(matches) == 1:
        cat, ev = matches[0]
        return (f"案例 {case.case_id} 唯一命中叶子类 {cat.category_id}"
                f"（priority={cat.priority}）；命中证据 {evidence_brief(ev)}")
    ids = "、".join(c.category_id for c, _ in matches)
    cat, ev = matches[0]
    return (f"案例 {case.case_id} 多命中 {len(matches)} 个叶子类 [{ids}]；"
            f"按确定性优先级(priority,category_id)消歧归入 {assigned}"
            f"（priority={cat.priority}）；首类命中证据 {evidence_brief(ev)}")


def classify_all(cases: Sequence[FailureCase], taxonomy: Taxonomy,
                 fingerprint: str = "") -> tuple[list[ClassificationRecord],
                                                 list[str], list[str]]:
    """主归类引擎：逐条判定恰好归入一类；多命中 / 零命中显式列出。

    返回 (records, multi_hit_ids, zero_hit_ids)。records 与 cases 等长且顺序一致。
    """
    records: list[ClassificationRecord] = []
    multi_hit: list[str] = []
    zero_hit: list[str] = []
    for case in cases:
        matches = evaluate_case(case, taxonomy)
        matched_ids = [c.category_id for c, _ in matches]
        assigned = resolve_assignment(matches)
        evidence = list(matches[0][1]) if matches else []
        reason = build_reason(case, matches, assigned)
        record = ClassificationRecord(
            case_id=case.case_id,
            assigned_category_id=assigned,
            matched_ids=matched_ids,
            hit_evidence=evidence,
            reason=reason,
            multi_match=len(matches) > 1,
            zero_match=len(matches) == 0,
            classified_at=case.observed_at,
            scheme_fingerprint=fingerprint,
        )
        records.append(record)
        if record.multi_match:
            multi_hit.append(case.case_id)
        if record.zero_match:
            zero_hit.append(case.case_id)
    return records, multi_hit, zero_hit


# ---------------------------------------------------------------------------
# 6. 守恒与分布统计数值内核
# ---------------------------------------------------------------------------


def compute_conservation(records: Sequence[ClassificationRecord],
                         cases: Sequence[FailureCase]) -> dict[str, Any]:
    """统计各类计数并校验"各类计数之和 = 失败案例总数"。"""
    by_category: dict[str, int] = {}
    for rec in records:
        if rec.assigned_category_id:
            key = rec.assigned_category_id
            by_category[key] = by_category.get(key, 0) + 1
    total = len(cases)
    classified = sum(by_category.values())
    if len(records) != total or classified != total:
        raise ConservationError(
            f"归类明细 {len(records)} 条 / 已归类 {classified} 条 / "
            f"案例总数 {total} 条，守恒被破坏")
    return {
        "total_cases": total,
        "classified_cases": classified,
        "by_category": by_category,
        "balanced": classified == total,
    }


def shannon_entropy(counts: Sequence[int]) -> float:
    """Shannon 熵（以 2 为底）：H = -Σ p_i log2(p_i)，p_i=0 的项贡献 0。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    value = 0.0
    for c in counts:
        n = int(c)
        if n <= 0:
            continue
        p = n / total
        value -= p * math.log2(p)
    return value


def normalized_entropy(counts: Sequence[int]) -> float:
    """归一化熵 H / log2(K)，K 为类别总数（含空类）；单类或空分布为 0。"""
    k = len(counts)
    if k <= 1:
        return 0.0
    denom = math.log2(k)
    if denom <= 0:
        return 0.0
    return shannon_entropy(counts) / denom


def herfindahl_index(counts: Sequence[int]) -> float:
    """HHI 集中度 = Σ p_i^2；完全均匀 K 类时为 1/K，单类独占时为 1。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    return sum((int(c) / total) ** 2 for c in counts)


def gini_coefficient(counts: Sequence[int]) -> float:
    """计数分布的 Gini 系数；完全均匀为 0，最大不均为 (K-1)/K。"""
    n = len(counts)
    total = sum(int(c) for c in counts)
    if n == 0 or total <= 0:
        return 0.0
    ordered = sorted(int(c) for c in counts)
    weighted = sum(i * c for i, c in enumerate(ordered, 1))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def top1_share(counts: Sequence[int]) -> float:
    """最大类的占比（top-1 集中度）。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    return max(int(c) for c in counts) / total


# ---------------------------------------------------------------------------
# 7. 代表案例、分布构建与大类聚合
# ---------------------------------------------------------------------------


def representative_sort_key(case: FailureCase,
                            strategy: str) -> tuple[float, float, str]:
    """代表案例排序键，全部确定性且带完整 tie-break（无随机）。"""
    ts = timestamp_key(case.observed_at)
    if strategy == "most_severe":
        return (-float(severity_rank(case)), ts, case.case_id)
    if strategy == "earliest":
        return (ts, -float(severity_rank(case)), case.case_id)
    if strategy == "highest_information":
        return (-float(information_content(case)), ts, case.case_id)
    raise ClassificationError(f"未知代表案例策略 {strategy!r}")


def select_representative(members: Sequence[FailureCase],
                          strategy: str) -> str:
    """按确定性规则从某类成员中选代表案例；空类返回空串。"""
    if not members:
        return ""
    chosen = min(members, key=lambda c: representative_sort_key(c, strategy))
    return chosen.case_id


def build_distribution(records: Sequence[ClassificationRecord],
                       cases: Sequence[FailureCase], taxonomy: Taxonomy,
                       strategy: str = DEFAULT_REPRESENTATIVE_STRATEGY
                       ) -> Distribution:
    """构建分布：覆盖全部叶子类（含空类 0），真实计数 / 占比 / 代表案例 / 熵。"""
    if strategy not in REPRESENTATIVE_STRATEGIES:
        raise ClassificationError(f"未知代表案例策略 {strategy!r}")
    total = len(cases)
    case_by_id = {c.case_id: c for c in cases}
    grouped: dict[str, list[FailureCase]] = {
        cid: [] for cid in taxonomy.leaf_ids()
    }
    for rec in records:
        if rec.assigned_category_id in grouped:
            grouped[rec.assigned_category_id].append(case_by_id[rec.case_id])
    stats: list[CategoryStat] = []
    for cat in taxonomy.leaf_categories():
        members = grouped[cat.category_id]
        cnt = len(members)
        proportion = (cnt / total) if total else 0.0
        representative = select_representative(members, strategy)
        stats.append(CategoryStat(
            category_id=cat.category_id,
            name=cat.name,
            parent_id=cat.parent_id,
            count=cnt,
            proportion=proportion,
            representative_case_id=representative,
            representative_rule=strategy,
            entropy_contribution=0.0,
        ))
    counts = [s.count for s in stats]
    entropy = shannon_entropy(counts)
    for stat in stats:
        if stat.count > 0 and total > 0:
            p = stat.count / total
            stat.entropy_contribution = -p * math.log2(p)
    return Distribution(
        stats=stats,
        total_cases=total,
        classified_cases=sum(counts),
        shannon_entropy=entropy,
        normalized_entropy=normalized_entropy(counts),
        herfindahl_index=herfindahl_index(counts),
        gini=gini_coefficient(counts),
        top1_share=top1_share(counts),
        category_count=len(stats),
        empty_category_count=sum(1 for s in stats if s.count == 0),
        representative_strategy=strategy,
    )


def aggregate_by_parent(stats: Sequence[CategoryStat],
                        taxonomy: Taxonomy) -> list[dict[str, Any]]:
    """双层结构的大类聚合：把叶子类计数按 parent_id 汇总（真实求和）。"""
    parent_names = {c.category_id: c.name
                    for c in taxonomy.categories if not c.is_leaf}
    buckets: dict[str, dict[str, Any]] = {}
    for stat in stats:
        pid = stat.parent_id.strip() or "(root)"
        if pid not in buckets:
            buckets[pid] = {
                "parent_id": pid,
                "parent_name": parent_names.get(pid, ""),
                "count": 0,
                "proportion": 0.0,
                "child_ids": [],
            }
        buckets[pid]["count"] += stat.count
        buckets[pid]["child_ids"].append(stat.category_id)
    total = sum(s.count for s in stats)
    for row in buckets.values():
        row["proportion"] = (row["count"] / total) if total else 0.0
    return [buckets[key] for key in sorted(buckets)]


# ---------------------------------------------------------------------------
# 8. 输入装载：require_input（必需）+ upstream（可选，如实登记）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any, data: Mapping[str, Any]) -> dict[str, Any]:
    """方法学参数：可被 ctx.config_value() 覆盖，允许枚举集合校验。"""
    local = data.get("configuration")
    local_map: Mapping[str, Any] = local if isinstance(local, Mapping) else {}
    strategy = ctx.config_value(
        "representative_strategy",
        local_map.get("representative_strategy",
                      DEFAULT_REPRESENTATIVE_STRATEGY))
    if strategy not in REPRESENTATIVE_STRATEGIES:
        strategy = DEFAULT_REPRESENTATIVE_STRATEGY
    max_terms = int(ctx.config_value(
        "max_evidence_terms",
        local_map.get("max_evidence_terms", DEFAULT_MAX_EVIDENCE_TERMS)))
    return {
        "representative_strategy": str(strategy),
        "max_evidence_terms": max_terms,
    }


def load_input(ctx: Any) -> dict[str, Any]:
    """读取必需输入材料；缺文件由框架抛 EvidenceError，绝不兜底。"""
    data = ctx.require_input("%03d_input" % STEP_NUM, kind="json")
    if not isinstance(data, dict):
        raise MissingInputError("063_input.json 顶层必须是对象")
    for key in ("taxonomy", "cases"):
        if key not in data:
            raise MissingInputError(f"063_input.json 缺字段 {key}")
    return data


def build_taxonomy(raw: Any) -> Taxonomy:
    """从输入字典构建并校验分类体系（尚未冻结）。"""
    if not isinstance(raw, Mapping):
        raise MissingInputError("taxonomy 必须是对象")
    raw_cats = raw.get("categories")
    if not isinstance(raw_cats, (list, tuple)) or not raw_cats:
        raise MissingInputError("taxonomy.categories 必须是非空列表")
    taxonomy = Taxonomy(
        version=str(raw.get("version", "") or ""),
        defined_at=str(raw.get("defined_at", "") or ""),
        note=str(raw.get("note", "") or ""),
        categories=[Category.from_dict(c) for c in raw_cats],
    )
    validate_taxonomy(taxonomy)
    return taxonomy


def build_cases(raw: Any) -> list[FailureCase]:
    """从输入列表构建失败案例集合，并校验 case_id 唯一。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise MissingInputError("cases 必须是非空列表")
    cases = [FailureCase.from_dict(c) for c in raw]
    ids = [c.case_id for c in cases]
    if len(ids) != len(set(ids)):
        raise CaseSchemaError("case_id 存在重复，无法逐条归类")
    return cases


def probe_upstream(ctx: Any) -> dict[str, Any]:
    """如实登记上游 062 产物可用 / 不可用；缺失不作失败、不伪造数据。"""
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    available = view is not None
    return {
        "available": bool(available),
        "step": UPSTREAM_STEP,
        "artifact": UPSTREAM_ARTIFACT,
        "note": ("上游产物存在，仅登记来源可用性；本步归类以必需输入为准"
                 if available else
                 "上游产物缺失，如实登记不可用；本步归类以必需输入为准"),
    }


# ---------------------------------------------------------------------------
# 9. 产物渲染：CSV 主产物 + JSON + JSONL + Markdown + 体系定义 + 核验
# ---------------------------------------------------------------------------


def render_distribution_rows(dist: Distribution) -> list[dict[str, Any]]:
    """CSV 主产物行：每类一行（含空类 0），字段可被 csv 解析器读回复算。"""
    return [
        {
            "category_id": s.category_id,
            "name": s.name,
            "parent_id": s.parent_id,
            "count": s.count,
            "proportion": s.proportion,
            "representative_case_id": s.representative_case_id,
            "representative_rule": s.representative_rule,
            "entropy_contribution": s.entropy_contribution,
        }
        for s in dist.stats
    ]


def render_csv_text(rows: Sequence[Mapping[str, Any]],
                    fieldnames: Sequence[str]) -> str:
    """内存版 CSV 渲染（标准 csv.DictWriter），供自测做字节级往返验证。"""
    buf = _sio.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(fieldnames),
                            lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buf.getvalue()


def parse_csv_text(text: str) -> list[dict[str, str]]:
    """内存版 CSV 解析（标准 csv.DictReader），供自测读回复算。"""
    return [dict(r) for r in csv.DictReader(_sio.StringIO(text))]


def render_detail_records(records: Sequence[ClassificationRecord]
                          ) -> list[dict[str, Any]]:
    """逐条归类明细 JSONL 记录：结果、命中证据、理由、时序、冻结指纹。"""
    return [rec.to_dict() for rec in records]


def render_taxonomy_payload(taxonomy: Taxonomy) -> dict[str, Any]:
    """体系定义文件：完整定义 + 冻结指纹 + 叶子类清单 + 数据血缘声明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "taxonomy": taxonomy.to_dict(),
        "frozen_fingerprint": taxonomy.frozen_fingerprint,
        "leaf_ids": taxonomy.leaf_ids(),
        "category_ids": taxonomy.category_ids(),
        "statement": "体系先定义并冻结后，才允许任何案例归类；"
                     "定义时间严格早于全部归类时间戳",
    }


def render_json_payload(taxonomy: Taxonomy, dist: Distribution,
                        cases: Sequence[FailureCase],
                        multi_hit: Sequence[str], zero_hit: Sequence[str],
                        conservation: Mapping[str, Any],
                        upstream: Mapping[str, Any],
                        parent_agg: Sequence[Mapping[str, Any]]
                        ) -> dict[str, Any]:
    """结构化 JSON 主数据：分布、守恒、时序、多/零命中、来源可用性。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "scheme_defined_at": taxonomy.defined_at,
        "frozen_fingerprint": taxonomy.frozen_fingerprint,
        "representative_strategy": dist.representative_strategy,
        "n_cases": len(cases),
        "distribution": dist.to_dict(),
        "parent_aggregation": list(parent_agg),
        "conservation": dict(conservation),
        "multi_hit_cases": list(multi_hit),
        "zero_hit_cases": list(zero_hit),
        "upstream_062": dict(upstream),
        "entropy_formula": "H = -sum(p_i * log2(p_i)); HHI = sum(p_i^2); "
                           "Gini 基于升序计数加权和",
    }


def render_verification_payload(taxonomy: Taxonomy,
                                dist: Distribution,
                                multi_hit: Sequence[str],
                                zero_hit: Sequence[str],
                                conservation: Mapping[str, Any],
                                upstream: Mapping[str, Any],
                                origins: Sequence[Mapping[str, Any]]
                                ) -> dict[str, Any]:
    """核验记录：显式列出多命中 / 零命中清单、悬空检查、守恒、来源。"""
    return {
        "step": STEP_NUM,
        "scheme_defined_at": taxonomy.defined_at,
        "frozen_fingerprint": taxonomy.frozen_fingerprint,
        "category_ids": taxonomy.category_ids(),
        "leaf_ids": taxonomy.leaf_ids(),
        "n_cases": dist.total_cases,
        "classified_cases": dist.classified_cases,
        "multi_hit_cases": list(multi_hit),
        "zero_hit_cases": list(zero_hit),
        "dangling_check": "passed",
        "chronology_check": "passed",
        "frozen_check": "passed",
        "conservation": dict(conservation),
        "representative_strategy": dist.representative_strategy,
        "reject_unclassified": True,
        "upstream_062": dict(upstream),
        "data_origins": [o.get("name", "") for o in origins],
    }


def render_self_test_payload(results: Sequence[Mapping[str, Any]]
                             ) -> dict[str, Any]:
    """自测记录：总数 / 通过数 / 逐用例明细。"""
    items = list(results)
    return {
        "total": len(items),
        "passed": sum(1 for c in items if c.get("passed")),
        "cases": items,
    }


def render_markdown(dist: Distribution, taxonomy: Taxonomy,
                    multi_hit: Sequence[str], zero_hit: Sequence[str],
                    conservation: Mapping[str, Any],
                    upstream: Mapping[str, Any],
                    parent_agg: Sequence[Mapping[str, Any]],
                    checks: Sequence[Check]) -> str:
    """Markdown 报告：体系定义、分布表、守恒、熵、代表规则、断言表。"""
    lines: list[str] = []
    lines.append("# 步骤 063 失败案例分类分布（体系先行 / 守恒 / 代表案例）")
    lines.append("")
    lines.append("> 本文件由程序依据本次真实归类结果渲染。分类体系先定义并冻结，")
    lines.append("> 再逐条归类；计数、占比与代表案例全部来自输入案例实时统计。")
    lines.append("")
    lines.append("## 1. 验收标准与职责（来自 steps_data.py）")
    lines.append("")
    lines.append(f"- 职责：{spec_of(STEP_NUM).duty}")
    lines.append(f"- 验收：{spec_of(STEP_NUM).acceptance}")
    lines.append(f"- 产物：`{ARTIFACT_CSV}`")
    lines.append("")
    lines.append("## 2. 分类体系（先定义、后归类）")
    lines.append("")
    lines.append(f"- 体系版本：`{taxonomy.version}`")
    lines.append(f"- 体系定义时间：`{taxonomy.defined_at}`")
    lines.append(f"- 冻结指纹：`{taxonomy.frozen_fingerprint}`")
    lines.append("- 定义时间严格早于全部案例的归类时间戳（见逐条明细）。")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别 ID", "名称", "父类", "叶子", "优先级", "边界", "定义时间"],
        [[c.category_id, c.name, c.parent_id or "(顶层)",
          "是" if c.is_leaf else "否", c.priority, c.boundary, c.defined_at]
         for c in taxonomy.categories]))
    lines.append("## 3. 失败类型分布（每类含计数与代表案例）")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别 ID", "名称", "父类", "计数", "占比", "代表案例", "选取规则"],
        [[s.category_id, s.name, s.parent_id or "(顶层)", s.count,
          f"{s.proportion:.6f}", s.representative_case_id or "(空类)",
          s.representative_rule]
         for s in dist.stats]))
    lines.append(f"- 案例总数：{dist.total_cases}；已归类：{dist.classified_cases}")
    lines.append(f"- 守恒：各类计数之和 {dist.classified_cases} = "
                 f"案例总数 {dist.total_cases}")
    lines.append(f"- 空类（计数 0，显式列出）：{dist.empty_category_count} 个")
    lines.append("")
    lines.append("## 4. 分布统计（Shannon 熵 / 集中度）")
    lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["Shannon 熵 H", f"{dist.shannon_entropy:.6f}"],
         ["归一化熵 H/log2(K)", f"{dist.normalized_entropy:.6f}"],
         ["HHI 集中度", f"{dist.herfindahl_index:.6f}"],
         ["Gini 系数", f"{dist.gini:.6f}"],
         ["Top-1 占比", f"{dist.top1_share:.6f}"],
         ["叶子类数 K", str(dist.category_count)]]))
    lines.append("## 5. 双层结构：大类聚合")
    lines.append("")
    lines.append(io.markdown_table(
        ["大类 ID", "名称", "计数", "占比", "子类"],
        [[p.get("parent_id", ""), p.get("parent_name", ""),
          p.get("count", 0), f"{float(p.get('proportion', 0.0)):.6f}",
          ",".join(p.get("child_ids", []))]
         for p in parent_agg]))
    lines.append("## 6. 多命中 / 零命中显式清单")
    lines.append("")
    lines.append(f"- 多命中案例：{list(multi_hit) or '无'}")
    lines.append(f"- 零命中（未归类）案例：{list(zero_hit) or '无'}")
    lines.append("- 零命中即判不合格；本次结果若非空，整步会被拦截。")
    lines.append("")
    lines.append("## 7. 数据血缘与来源可用性")
    lines.append("")
    lines.append(f"- 上游 062 可用：{'是' if upstream.get('available') else '否'}")
    lines.append(f"- 上游登记：{upstream.get('note', '')}")
    lines.append(f"- 守恒明细：{conservation.get('by_category', {})}")
    lines.append("")
    lines.append("## 8. 验收断言逐条结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    lines.append("## 9. 口径说明")
    lines.append("")
    lines.append("- 代表案例按确定性规则选取（无随机）：most_severe / "
                 "earliest / highest_information，带完整 tie-break。")
    lines.append("- 命中证据只是可解释的归类依据，不等于根因已查明。")
    lines.append("- 自检模式使用明确标注 SYNTHETIC 的材料，产物不是科研证据。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 10. 内嵌自测：确定性、不依赖外部文件或网络的已知参考值用例
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造单个自测用例；数值型可给绝对容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _demo_taxonomy() -> Taxonomy:
    """自测专用的小型体系（两个大类 + 三个叶子类），完全内存构造。"""
    return Taxonomy(
        version="TAX-DEMO",
        defined_at="2025-01-01T00:00:00Z",
        note="自测用体系，先定义后归类",
        categories=[
            Category("P_A", "大类A", "", False, {}, "聚合层",
                     "2025-01-01T00:00:00Z", 0),
            Category("P_B", "大类B", "", False, {}, "聚合层",
                     "2025-01-01T00:00:00Z", 0),
            Category("L_R", "推理", "P_A", True,
                     {"operator": "any", "fields": ["description"],
                      "terms": ["reasoning", "推理"],
                      "case_sensitive": False, "match_mode": "substring"},
                     "推理链路边界", "2025-01-01T00:00:00Z", 10),
            Category("L_T", "超时", "P_B", True,
                     {"operator": "any", "fields": ["description"],
                      "terms": ["timeout", "超时"],
                      "case_sensitive": False, "match_mode": "substring"},
                     "时延边界", "2025-01-01T00:00:00Z", 20),
            Category("L_F", "格式", "P_B", True,
                     {"operator": "all", "fields": ["description"],
                      "terms": ["format", "schema"],
                      "case_sensitive": False, "match_mode": "substring"},
                     "格式边界", "2025-01-01T00:00:00Z", 30),
        ],
    )


def _demo_cases() -> list[FailureCase]:
    """自测专用案例集：单命中、多命中、零命中、空类各覆盖。"""
    return [
        FailureCase("F1", "q1", "ok", "err", "env1", "high",
                    "2025-03-01T00:00:00Z", "模型推理 reasoning 出错", ""),
        FailureCase("F2", "q2", "ok", "err", "env1", "critical",
                    "2025-03-02T00:00:00Z", "推理逻辑断裂", ""),
        FailureCase("F3", "q3", "ok", "err", "env1", "medium",
                    "2025-03-03T00:00:00Z", "推理错误且请求 timeout 超时", ""),
        FailureCase("F4", "q4", "ok", "err", "env1", "low",
                    "2025-03-04T00:00:00Z", "调用 timeout 超时", ""),
        FailureCase("F5", "q5", "ok", "err", "env1", "low",
                    "2025-03-05T00:00:00Z", "返回 timeout 超时", ""),
        FailureCase("F6", "q6", "ok", "err", "env1", "medium",
                    "2025-03-06T00:00:00Z", "format 与 schema 都异常", ""),
    ]


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖全部关键函数与已知参考值，不读外部文件。"""
    cases: list[dict[str, Any]] = []

    # --- 文本规范化 / 分词 ---
    cases.append(_case("normalize_text_basic",
                       normalize_text("  A，B! "), "a b"))
    cases.append(_case("normalize_text_nfkc",
                       normalize_text("ＡＢＣ１２３"), "abc123"))
    cases.append(_case("normalize_text_empty", normalize_text(None), ""))
    cases.append(_case("tokenize_english",
                       tokenize("alpha beta"), ["alpha", "beta"]))
    cases.append(_case("tokenize_cjk",
                       tokenize("推理"), ["推", "理"]))
    cases.append(_case("tokenize_mixed",
                       tokenize("A 推理 B"), ["a", "推", "理", "b"]))

    # --- 时间戳 ---
    cases.append(_case("timestamp_iso_z",
                       parse_timestamp("2025-03-14T10:00:00Z").isoformat(),
                       "2025-03-14T10:00:00+00:00"))
    cases.append(_case("timestamp_date_only",
                       parse_timestamp("2025-03-14").isoformat(),
                       "2025-03-14T00:00:00+00:00"))
    cases.append(_case("timestamp_strict_before_true",
                       timestamp_strictly_before("2025-01-01T00:00:00Z",
                                                 "2025-02-01T00:00:00Z"), True))
    cases.append(_case("timestamp_strict_before_equal_false",
                       timestamp_strictly_before("2025-01-01T00:00:00Z",
                                                 "2025-01-01T00:00:00Z"), False))
    bad_ts = False
    try:
        parse_timestamp("not-a-date")
    except TimestampError:
        bad_ts = True
    cases.append(_case("timestamp_invalid_raises", bad_ts, True))

    # --- JSON / SHA-256 / 编辑距离 ---
    cases.append(_case("canonical_json_key_order_stable",
                       canonical_json({"b": 1, "a": 2}),
                       canonical_json({"a": 2, "b": 1})))
    cases.append(_case("sha256_known_abc",
                       sha256_hex("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))

    # --- 数据模型 JSON 往返（6 个 dataclass） ---
    cat = Category("L_X", "名称", "P_A", True,
                   {"operator": "any", "fields": ["description"],
                    "terms": ["x"], "case_sensitive": False,
                    "match_mode": "substring"},
                   "边界", "2025-01-01T00:00:00Z", 7)
    cases.append(_case("category_roundtrip",
                       Category.from_dict(cat.to_dict()).to_dict(), cat.to_dict()))
    tax = _demo_taxonomy()
    cases.append(_case("taxonomy_roundtrip",
                       Taxonomy.from_dict(tax.to_dict()).to_dict(), tax.to_dict()))
    fc = _demo_cases()[0]
    cases.append(_case("failurecase_roundtrip",
                       FailureCase.from_dict(fc.to_dict()).to_dict(), fc.to_dict()))
    rec = ClassificationRecord("F1", "L_R", ["L_R"],
                               [{"field": "description", "term": "推理",
                                 "mode": "substring", "snippet": "推理"}],
                               "理由", False, False,
                               "2025-03-01T00:00:00Z", "fp")
    cases.append(_case("classificationrecord_roundtrip",
                       ClassificationRecord.from_dict(rec.to_dict()).to_dict(),
                       rec.to_dict()))
    stat = CategoryStat("L_R", "推理", "P_A", 3, 0.5, "F2",
                        "most_severe", 0.5)
    cases.append(_case("categorystat_roundtrip",
                       CategoryStat.from_dict(stat.to_dict()).to_dict(),
                       stat.to_dict()))
    dist = build_distribution(
        classify_all(_demo_cases(), tax)[0], _demo_cases(), tax)
    cases.append(_case("distribution_roundtrip",
                       Distribution.from_dict(dist.to_dict()).to_dict(),
                       dist.to_dict()))

    # --- 数据模型非法输入 ---
    bad_cat = False
    try:
        Category.from_dict({"name": "无ID"})
    except TaxonomySchemaError:
        bad_cat = True
    cases.append(_case("category_missing_id_raises", bad_cat, True))
    bad_case = False
    try:
        FailureCase.from_dict({"case_id": "X", "input": "i"})
    except CaseSchemaError:
        bad_case = True
    cases.append(_case("case_missing_fields_raises", bad_case, True))
    bad_sev = False
    try:
        FailureCase.from_dict({"case_id": "X", "input": "i", "expected": "e",
                               "actual": "a", "env_ref": "r",
                               "severity": "extreme"})
    except CaseSchemaError:
        bad_sev = True
    cases.append(_case("case_bad_severity_raises", bad_sev, True))

    # --- 体系校验与冻结指纹 ---
    cases.append(_case("validate_taxonomy_ok", validate_taxonomy(tax), True))
    cases.append(_case("taxonomy_leaf_ids",
                       tax.leaf_ids(), ["L_R", "L_T", "L_F"]))
    dup = Taxonomy("V", "2025-01-01T00:00:00Z", "",
                   [Category("L_R", "a", "", True,
                             {"terms": ["x"]}, "", "2025-01-01T00:00:00Z"),
                    Category("L_R", "b", "", True,
                             {"terms": ["y"]}, "", "2025-01-01T00:00:00Z")])
    dup_bad = False
    try:
        validate_taxonomy(dup)
    except TaxonomySchemaError:
        dup_bad = True
    cases.append(_case("duplicate_category_ids_raise", dup_bad, True))
    dangling_parent = Taxonomy("V", "2025-01-01T00:00:00Z", "",
                               [Category("L_R", "a", "NOPE", True,
                                         {"terms": ["x"]}, "",
                                         "2025-01-01T00:00:00Z")])
    parent_bad = False
    try:
        validate_taxonomy(dangling_parent)
    except TaxonomySchemaError:
        parent_bad = True
    cases.append(_case("dangling_parent_raises", parent_bad, True))
    empty_rule = Taxonomy("V", "2025-01-01T00:00:00Z", "",
                          [Category("L_R", "a", "", True, {}, "",
                                    "2025-01-01T00:00:00Z")])
    rule_bad = False
    try:
        validate_taxonomy(empty_rule)
    except TaxonomySchemaError:
        rule_bad = True
    cases.append(_case("empty_leaf_rule_raises", rule_bad, True))
    fp1 = taxonomy_fingerprint(tax)
    tax_frozen = freeze_taxonomy(_demo_taxonomy())
    cases.append(_case("fingerprint_stable", fp1,
                       taxonomy_fingerprint(_demo_taxonomy())))
    cases.append(_case("frozen_verify_ok",
                       verify_frozen_fingerprint(tax_frozen), True))
    changed = _demo_taxonomy()
    changed.categories[2].boundary = "被改动"
    cases.append(_case("fingerprint_sensitive_to_change",
                       taxonomy_fingerprint(changed) != fp1, True))
    tampered = _demo_taxonomy()
    tampered.frozen_fingerprint = "deadbeef"
    frozen_bad = False
    try:
        verify_frozen_fingerprint(tampered)
    except FrozenSchemeError:
        frozen_bad = True
    cases.append(_case("tampered_fingerprint_raises", frozen_bad, True))

    # --- 时序：先定义后归类 ---
    demo = _demo_cases()
    cases.append(_case("chronology_ok", validate_chronology(tax, demo), True))
    late = Taxonomy("V", "2026-01-01T00:00:00Z", "",
                    [Category("L_R", "a", "", True,
                              {"operator": "any", "fields": ["description"],
                               "terms": ["推理"], "case_sensitive": False,
                               "match_mode": "substring"},
                              "", "2026-01-01T00:00:00Z", 1)])
    chrono_bad = False
    try:
        validate_chronology(late, demo)
    except ChronologyError:
        chrono_bad = True
    cases.append(_case("chronology_violation_raises", chrono_bad, True))

    # --- 规则引擎 ---
    single = match_rule(demo[0], tax.by_id()["L_R"])
    cases.append(_case("match_rule_single_hit", len(single) >= 1, True))
    cases.append(_case("match_rule_hit_field",
                       single[0]["field"] if single else "", "description"))
    cases.append(_case("match_rule_no_hit",
                       match_rule(demo[0], tax.by_id()["L_T"]), []))
    all_ev = match_rule(demo[5], tax.by_id()["L_F"])
    cases.append(_case("match_rule_all_operator_hit", len(all_ev) >= 2, True))
    cases.append(_case("match_rule_all_operator_reject",
                       match_rule(demo[0], tax.by_id()["L_F"]), []))
    evals = evaluate_case(demo[2], tax)
    cases.append(_case("evaluate_case_multi_match_ids",
                       [c.category_id for c, _ in evals], ["L_R", "L_T"]))
    cases.append(_case("resolve_assignment_priority",
                       resolve_assignment(evals), "L_R"))
    cases.append(_case("resolve_assignment_empty",
                       resolve_assignment([]), ""))
    records, multi, zero = classify_all(demo, tax, "FP-DEMO")
    cases.append(_case("classify_all_record_count",
                       len(records), len(demo)))
    cases.append(_case("classify_all_exactly_one_each",
                       all(bool(r.assigned_category_id) for r in records), True))
    cases.append(_case("classify_all_multi_listed", multi, ["F3"]))
    cases.append(_case("classify_all_zero_listed", zero, []))
    cases.append(_case("classify_all_fingerprint_bound",
                       all(r.scheme_fingerprint == "FP-DEMO" for r in records),
                       True))
    cases.append(_case("classify_all_reason_present",
                       all(bool(r.reason) for r in records), True))
    cases.append(_case("classify_all_evidence_present",
                       all(len(r.hit_evidence) >= 1 for r in records), True))
    cases.append(_case("validate_no_dangling_ok",
                       validate_no_dangling(records, tax, demo), True))
    dangling_rec = [ClassificationRecord("F1", "GHOST", ["GHOST"])]
    dangling_bad = False
    try:
        validate_no_dangling(dangling_rec, tax, demo)
    except DanglingCategoryError:
        dangling_bad = True
    cases.append(_case("dangling_assigned_id_raises", dangling_bad, True))
    claimed_bad = False
    try:
        claimed = list(demo)
        claimed[0] = FailureCase("F1", "q", "e", "a", "r", "low",
                                 "2025-03-01T00:00:00Z", "x", "GHOST")
        validate_no_dangling(records, tax, claimed)
    except DanglingCategoryError:
        claimed_bad = True
    cases.append(_case("dangling_claimed_id_raises", claimed_bad, True))
    enforce_bad = False
    try:
        enforce_full_classification(
            [ClassificationRecord("F1", "", [], [], "", False, True)], ["F1"])
    except ClassificationError:
        enforce_bad = True
    cases.append(_case("unclassified_rejected", enforce_bad, True))
    cases.append(_case("full_classification_ok",
                       enforce_full_classification(records, zero), True))

    # --- 守恒与分布统计数值内核（已知参考值） ---
    cons = compute_conservation(records, demo)
    cases.append(_case("conservation_balanced", cons["balanced"], True))
    cases.append(_case("conservation_sum", cons["classified_cases"],
                       len(demo)))
    broken_bad = False
    try:
        compute_conservation(records[:3], demo)
    except ConservationError:
        broken_bad = True
    cases.append(_case("conservation_violation_raises", broken_bad, True))
    cases.append(_case("shannon_uniform_4",
                       shannon_entropy([1, 1, 1, 1]), 2.0, tolerance=1e-12))
    cases.append(_case("shannon_single_class",
                       shannon_entropy([4, 0, 0, 0]), 0.0, tolerance=1e-12))
    cases.append(_case("shannon_empty",
                       shannon_entropy([0, 0]), 0.0, tolerance=1e-12))
    cases.append(_case("normalized_entropy_uniform_4",
                       normalized_entropy([1, 1, 1, 1]), 1.0,
                       tolerance=1e-12))
    cases.append(_case("hhi_uniform_4",
                       herfindahl_index([1, 1, 1, 1]), 0.25,
                       tolerance=1e-12))
    cases.append(_case("hhi_single_class",
                       herfindahl_index([4, 0, 0, 0]), 1.0,
                       tolerance=1e-12))
    cases.append(_case("gini_uniform_4",
                       gini_coefficient([1, 1, 1, 1]), 0.0,
                       tolerance=1e-12))
    cases.append(_case("gini_max_4",
                       gini_coefficient([0, 0, 0, 4]), 0.75,
                       tolerance=1e-12))
    cases.append(_case("top1_share_skewed",
                       top1_share([1, 1, 2]), 0.5, tolerance=1e-12))

    # --- 分布构建、空类、代表案例确定性 ---
    built = build_distribution(records, demo, tax, "most_severe")
    cases.append(_case("distribution_covers_all_leaf",
                       [s.category_id for s in built.stats],
                       ["L_R", "L_T", "L_F"]))
    cases.append(_case("distribution_count_sum",
                       sum(s.count for s in built.stats), len(demo)))
    cases.append(_case("distribution_proportion_sum",
                       sum(s.proportion for s in built.stats), 1.0,
                       tolerance=1e-12))
    cases.append(_case("distribution_empty_class_count",
                       built.empty_category_count, 0))
    empty_demo = [c for c in demo if c.case_id != "F6"]
    empty_records = classify_all(empty_demo, tax)[0]
    empty_dist = build_distribution(empty_records, empty_demo, tax)
    zero_stat = [s for s in empty_dist.stats if s.count == 0]
    cases.append(_case("empty_class_explicit_zero",
                       bool(zero_stat) and zero_stat[0].count == 0, True))
    cases.append(_case("empty_class_rep_is_blank",
                       bool(zero_stat) and zero_stat[0].representative_case_id == "",
                       True))
    r_members = [c for c in demo if c.case_id in ("F1", "F2", "F3")]
    cases.append(_case("representative_most_severe",
                       select_representative(r_members, "most_severe"), "F2"))
    cases.append(_case("representative_earliest",
                       select_representative(r_members, "earliest"), "F1"))
    cases.append(_case("representative_highest_information",
                       select_representative(
                           [demo[0], demo[2]], "highest_information"), "F3"))
    cases.append(_case("representative_deterministic_repeat",
                       select_representative(r_members, "most_severe"),
                       select_representative(r_members, "most_severe")))
    cases.append(_case("representative_empty_members",
                       select_representative([], "most_severe"), ""))
    bad_strategy = False
    try:
        select_representative(r_members, "random")
    except ClassificationError:
        bad_strategy = True
    cases.append(_case("representative_unknown_strategy_raises",
                       bad_strategy, True))
    agg = aggregate_by_parent(built.stats, tax)
    cases.append(_case("parent_aggregation_conserves",
                       sum(p["count"] for p in agg),
                       sum(s.count for s in built.stats)))
    cases.append(_case("parent_aggregation_two_parents", len(agg), 2))

    # --- 渲染与 CSV 内存往返 ---
    rows = render_distribution_rows(built)
    cases.append(_case("render_rows_count", len(rows), len(built.stats)))
    cases.append(_case("render_rows_fieldnames",
                       tuple(rows[0].keys()), CSV_FIELDS))
    csv_text = render_csv_text(rows, CSV_FIELDS)
    cases.append(_case("csv_text_header",
                       csv_text.splitlines()[0], ",".join(CSV_FIELDS)))
    readback = parse_csv_text(csv_text)
    cases.append(_case("csv_readback_rows", len(readback), len(rows)))
    cases.append(_case("csv_readback_conservation",
                       sum(int(r["count"]) for r in readback), len(demo)))
    detail = render_detail_records(records)
    cases.append(_case("detail_record_keys",
                       tuple(sorted(detail[0].keys())),
                       tuple(sorted(DETAIL_FIELDS))))
    cases.append(_case("detail_json_roundtrip",
                       json.loads(json.dumps(detail[0], ensure_ascii=False,
                                             sort_keys=True)),
                       detail[0]))
    md = render_markdown(built, tax, multi, zero, cons,
                         {"available": False, "note": "自测"},
                         agg, [])
    cases.append(_case("markdown_contains_leaf_ids",
                       all(cid in md for cid in tax.leaf_ids()), True))
    cases.append(_case("markdown_states_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    tax_payload = render_taxonomy_payload(tax_frozen)
    cases.append(_case("taxonomy_payload_fingerprint",
                       tax_payload["frozen_fingerprint"],
                       tax_frozen.frozen_fingerprint))
    st_payload = render_self_test_payload([{"name": "a", "passed": True},
                                           {"name": "b", "passed": False}])
    cases.append(_case("self_test_payload_counts",
                       (st_payload["total"], st_payload["passed"]), (2, 1)))

    # --- 规格一致性 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_rel_matches_spec",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_CSV))
    cases.append(_case("case_field_count", len(fc.to_dict()), 9))

    return cases


# ---------------------------------------------------------------------------
# 11. Step063：装载 → 冻结 → 归类 → 统计 → 写产物 → 验收
# ---------------------------------------------------------------------------


class Step063(Step):
    """063 failure_classification：体系先行的失败案例分类统计与守恒复算。"""

    SPEC_NUM = 63  # 与 steps_data.py 的 num=63 对应（审计按字面量校验）
    requires_human = False
    description = ("先定义并冻结分类体系，再逐条用可解释规则归类；"
                   "产出每类计数/占比/确定性代表案例的分布表与分布统计")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.taxonomy: Taxonomy | None = None
        self.cases: list[FailureCase] = []
        self.records: list[ClassificationRecord] = []
        self.multi_hit_cases: list[str] = []
        self.zero_hit_cases: list[str] = []
        self.conservation: dict[str, Any] = {}
        self.distribution: Distribution | None = None
        self.parent_aggregation: list[dict[str, Any]] = []
        self.upstream_info: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        """装载输入、构建并冻结体系、构建案例集合。"""
        data = load_input(self.ctx)
        self.config = effective_config(self.ctx, data)
        taxonomy = build_taxonomy(data.get("taxonomy"))
        self.taxonomy = freeze_taxonomy(taxonomy)
        self.cases = build_cases(data.get("cases"))

    def _validate(self) -> None:
        """体系时序、冻结指纹、悬空引用、全归类、守恒的真实校验。"""
        assert self.taxonomy is not None
        validate_chronology(self.taxonomy, self.cases)
        verify_frozen_fingerprint(self.taxonomy)
        records, multi, zero = classify_all(
            self.cases, self.taxonomy, self.taxonomy.frozen_fingerprint)
        validate_no_dangling(records, self.taxonomy, self.cases)
        enforce_full_classification(records, zero)
        verify_frozen_fingerprint(self.taxonomy)
        self.records = records
        self.multi_hit_cases = multi
        self.zero_hit_cases = zero
        self.conservation = compute_conservation(records, self.cases)

    def _analyze(self) -> None:
        """构建分布与大类聚合，并登记上游来源可用性。"""
        assert self.taxonomy is not None
        strategy = str(self.config["representative_strategy"])
        self.distribution = build_distribution(
            self.records, self.cases, self.taxonomy, strategy)
        self.parent_aggregation = aggregate_by_parent(
            self.distribution.stats, self.taxonomy)
        self.upstream_info = probe_upstream(self.ctx)

    def _write(self) -> list[Any]:
        """写主产物 + 结构化 JSON + 逐条 JSONL + 体系定义 + MD + 核验 + 自测。"""
        assert self.taxonomy is not None
        assert self.distribution is not None
        store = self.store
        self.selftest_results = self_test()
        dist = self.distribution
        tax = self.taxonomy
        written: list[Any] = []

        csv_rows = render_distribution_rows(dist)
        written.append(store.write_csv(
            ARTIFACT_CSV, csv_rows, fieldnames=list(CSV_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_JSON, render_json_payload(
                tax, dist, self.cases, self.multi_hit_cases,
                self.zero_hit_cases, self.conservation,
                self.upstream_info, self.parent_aggregation)))
        written.append(store.write_jsonl(
            ARTIFACT_DETAIL, render_detail_records(self.records)))
        written.append(store.write_json(
            ARTIFACT_TAXONOMY, render_taxonomy_payload(tax)))
        written.append(store.write_json(
            ARTIFACT_PARENT, {
                "step": STEP_NUM,
                "parent_aggregation": self.parent_aggregation,
                "leaf_count": len(dist.stats),
            }))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION, render_verification_payload(
                tax, dist, self.multi_hit_cases, self.zero_hit_cases,
                self.conservation, self.upstream_info,
                self.ctx.data_origins)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        # 报告内要渲染验收断言表，存在自引用；两遍渲染使报告内断言状态与
        # 最终实际状态一致（第一遍用预览断言，第二遍用最终断言覆写）。
        preview_checks = self._checks(report_text="")
        preview_report = render_markdown(
            dist, tax, self.multi_hit_cases, self.zero_hit_cases,
            self.conservation, self.upstream_info, self.parent_aggregation,
            preview_checks)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(
            dist, tax, self.multi_hit_cases, self.zero_hit_cases,
            self.conservation, self.upstream_info, self.parent_aggregation,
            final_checks)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        """执行：装载 → 冻结 → 归类 → 统计 → 写产物 → 返回结果。"""
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=UPSTREAM_STEP)
        self._load()
        self._validate()
        self._analyze()
        written = self._write()
        assert self.distribution is not None
        assert self.taxonomy is not None
        dist = self.distribution
        return self.ctx.result(
            artifacts=written,
            metrics={
                "n_cases": dist.total_cases,
                "classified_cases": dist.classified_cases,
                "n_categories": len(self.taxonomy.category_ids()),
                "n_leaf_categories": len(self.taxonomy.leaf_ids()),
                "empty_categories": dist.empty_category_count,
                "multi_hit_cases": len(self.multi_hit_cases),
                "zero_hit_cases": len(self.zero_hit_cases),
                "shannon_entropy": dist.shannon_entropy,
                "herfindahl_index": dist.herfindahl_index,
                "frozen_fingerprint": self.taxonomy.frozen_fingerprint,
                "representative_strategy": dist.representative_strategy,
                "upstream_062_available": bool(self.upstream_info.get("available")),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "conservation_balanced": bool(self.conservation.get("balanced")),
            },
            note="分类体系先定义冻结后逐条归类；计数、占比与代表案例"
                 "全部由输入案例实时统计，守恒与指纹可复算",
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 063 验收标准逐条转成基于产物内容 / 真实复算的断言（≥10 条）。"""
        dist = self.distribution
        tax = self.taxonomy
        checks: list[Check] = []
        if dist is None or tax is None:
            return [Check("state_loaded", False, "归类状态未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""

        # --- CSV 主产物与守恒复算 ---
        csv_path = self.store.resolve(ARTIFACT_CSV)
        checks.append(Check(
            "csv_main_artifact_exists", csv_path.is_file(),
            f"主产物 {ARTIFACT_CSV} {'存在' if csv_path.is_file() else '缺失'}",
            ARTIFACT_CSV))
        try:
            rows = io.read_csv(csv_path)
        except (FileNotFoundError, OSError, ValueError):
            rows = []
        checks.append(Check(
            "csv_rowcount_equals_leaf_categories",
            len(rows) == len(tax.leaf_ids()),
            f"CSV 行数 {len(rows)} / 叶子类 {len(tax.leaf_ids())}",
            ARTIFACT_CSV))
        numeric_counts = [int(r["count"]) for r in rows
                          if str(r.get("count", "")).strip().isdigit()]
        checks.append(Check(
            "csv_counts_conserve_total_cases",
            bool(rows) and sum(numeric_counts) == dist.total_cases,
            f"CSV 复算计数和 {sum(numeric_counts)} == 案例总数 {dist.total_cases}",
            ARTIFACT_CSV))
        try:
            proportion_sum = sum(float(r["proportion"]) for r in rows)
        except (ValueError, TypeError, KeyError):
            proportion_sum = -1.0
        checks.append(Check(
            "csv_proportions_sum_to_one",
            abs(proportion_sum - 1.0) < 1e-6,
            f"占比之和 {proportion_sum:.9f} 应约为 1.0", ARTIFACT_CSV))
        row_ids = {r.get("category_id", "") for r in rows}
        checks.append(Check(
            "every_leaf_category_has_count_row",
            bool(rows) and set(tax.leaf_ids()).issubset(row_ids),
            f"分布表覆盖叶子类 {sorted(set(tax.leaf_ids()) & row_ids)}",
            ARTIFACT_CSV))
        zero_row_ids = {r.get("category_id", "") for r in rows
                        if str(r.get("count", "")).strip() in ("0", "0.0")}
        empty_ids = {s.category_id for s in dist.stats if s.count == 0}
        checks.append(Check(
            "empty_categories_explicitly_listed_with_zero",
            zero_row_ids == empty_ids,
            f"空类显式列出 {sorted(zero_row_ids)}，期望 {sorted(empty_ids)}",
            ARTIFACT_CSV))

        # --- 代表案例确定性重算 ---
        case_by_id = {c.case_id: c for c in self.cases}
        grouped: dict[str, list[FailureCase]] = {
            cid: [] for cid in tax.leaf_ids()}
        for rec in self.records:
            if rec.assigned_category_id in grouped:
                grouped[rec.assigned_category_id].append(
                    case_by_id[rec.case_id])
        rep_ok = bool(rows)
        for row in rows:
            cid = row.get("category_id", "")
            if cid in grouped:
                expected = select_representative(
                    grouped[cid], dist.representative_strategy)
                if expected != row.get("representative_case_id", ""):
                    rep_ok = False
        checks.append(Check(
            "representative_cases_deterministic_recomputed",
            rep_ok, "代表案例按确定性规则重算与 CSV 一致（无随机）",
            ARTIFACT_CSV))

        # --- 逐条明细：行数、理由、命中证据、多/零命中显式字段 ---
        try:
            detail = io.read_jsonl(self.store.resolve(ARTIFACT_DETAIL))
        except (FileNotFoundError, OSError, ValueError):
            detail = []
        checks.append(Check(
            "detail_rowcount_matches_cases",
            len(detail) == dist.total_cases and bool(detail),
            f"明细 {len(detail)} 行 / 案例 {dist.total_cases} 条",
            ARTIFACT_DETAIL))
        checks.append(Check(
            "every_detail_has_reason_and_evidence",
            bool(detail) and all(
                bool(d.get("reason")) and len(d.get("hit_evidence") or []) >= 1
                for d in detail),
            "逐条明细均含归类理由与命中证据", ARTIFACT_DETAIL))
        checks.append(Check(
            "multi_and_zero_hit_flags_explicit",
            bool(detail) and all(
                "multi_match" in d and "zero_match" in d and "matched_ids" in d
                for d in detail),
            "每条明细显式列出多命中 / 零命中标志与命中类别列表",
            ARTIFACT_DETAIL))
        zero_from_detail = sorted(
            d.get("case_id", "") for d in detail if d.get("zero_match"))
        checks.append(Check(
            "no_unclassified_cases",
            not zero_from_detail and not self.zero_hit_cases,
            f"零命中案例 {zero_from_detail}；验收要求未归类即判不合格",
            ARTIFACT_VERIFICATION))

        # --- 体系先行：定义时间、冻结指纹、无悬空 ---
        chrono_ok = bool(detail)
        try:
            defined_dt = parse_timestamp(tax.defined_at)
            for d in detail:
                if not timestamp_strictly_before(defined_dt,
                                                 d.get("classified_at", "")):
                    chrono_ok = False
        except TimestampError:
            chrono_ok = False
        checks.append(Check(
            "scheme_defined_before_all_classifications",
            chrono_ok,
            f"体系定义时间 {tax.defined_at} 严格早于全部归类时间戳",
            ARTIFACT_TAXONOMY))
        try:
            tax_payload = self.store.read_json(ARTIFACT_TAXONOMY)
            rebuilt = Taxonomy.from_dict(tax_payload["taxonomy"])
            fp_ok = tax_payload["frozen_fingerprint"] == \
                taxonomy_fingerprint(rebuilt)
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            fp_ok = False
        fp_bound = bool(detail) and all(
            d.get("scheme_fingerprint") == tax.frozen_fingerprint
            for d in detail)
        checks.append(Check(
            "frozen_fingerprint_stable_and_bound_to_details",
            fp_ok and fp_bound,
            f"冻结指纹 {tax.frozen_fingerprint[:12]}… 与体系定义、逐条明细一致",
            ARTIFACT_TAXONOMY))
        valid_ids = set(tax.category_ids())
        no_dangling = bool(detail) and all(
            d.get("assigned_category_id", "") in valid_ids
            and all(m in valid_ids for m in (d.get("matched_ids") or []))
            for d in detail)
        checks.append(Check(
            "no_dangling_category_ids",
            no_dangling,
            "归类使用的全部类别 ID 均存在于冻结体系（悬空即拦截）",
            ARTIFACT_TAXONOMY))

        # --- 熵与结构化 JSON 往返 ---
        h_recomputed = shannon_entropy(numeric_counts)
        try:
            json_payload = self.store.read_json(ARTIFACT_JSON)
            h_declared = float(json_payload["distribution"]["shannon_entropy"])
            roundtrip_ok = (Distribution.from_dict(
                json_payload["distribution"]).to_dict()
                == json_payload["distribution"])
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            h_declared = -1.0
            roundtrip_ok = False
        checks.append(Check(
            "shannon_entropy_recomputable_from_csv",
            abs(h_recomputed - h_declared) < 1e-9,
            f"从 CSV 计数复算 H={h_recomputed:.9f} 与 JSON 声明一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok, "结构化 JSON 反序列化后与写入内容一致",
            ARTIFACT_JSON))

        # --- Markdown 报告与内嵌自测 ---
        checks.append(Check(
            "markdown_contains_all_categories",
            bool(report_text) and all(cid in report_text
                                      for cid in tax.leaf_ids()),
            "Markdown 报告包含全部叶子类 ID", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过", ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step063


# ---------------------------------------------------------------------------
# 12. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 063 failure_classification：体系先行的失败分类统计")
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
