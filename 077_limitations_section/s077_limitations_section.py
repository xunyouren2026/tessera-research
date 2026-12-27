# -*- coding: utf-8 -*-
"""步骤 077/100 · limitations_section（写局限性：样本、范围、主观性、版本依赖）。

规格唯一来源：项目根 steps_data.py 的 num=77 记录，本模块不另写一套规格。
    职责  : 写局限性：样本、范围、主观性、版本依赖
    输入  : 072/074/075 + 全部 flag（本步另要求研究者录入 077_input.json）
    输出  : 局限性章节
    产物  : outputs/077_limitations.md
    验收  : 至少覆盖四类；每条局限对应证据；审稿人必问项先自答
    分级  : G3

本模块把「局限性章节撰写」转成可复算的覆盖度计算，真实完成的工作：

    1. 四类覆盖校验：样本 / 范围 / 主观性 / 版本依赖是固定枚举，不是自由
       文本。程序按类别统计局限条目数，任何一类低于配置下限（默认 1 条）
       都记为阻断级缺口，整步判定不合格，不生成"看起来写完"的章节稿。
    2. 证据绑定校验：每条局限必须引用至少一条已登记的证据编号；引用了
       证据登记表里不存在的编号即阻断。绑定关系写入 CSV，逐行给出证据的
       来源步骤、定位符与类型，可从产物反向复算，不靠正文措辞判断。
    3. 审稿人必问项自答校验：每个必问项必须有答句（按去空白后的字符数
       校验下限）、必须回指至少一条已登记的局限、必须引用已登记证据。
       缺答句、答句过短、未回指局限、回指未知局限都是阻断项；必问项之间
       的高度相似会被登记为疑似重复，供作者合并。
    4. flag 归并校验：输入里积累的全部研究 flag（来自 072/074/075 等上游
       步骤）逐条进入账本。激活状态的 flag 必须被至少一条局限通过 flag_ids
       吸收，否则阻断；未激活的 flag 只登记不计入覆盖分母。局限引用未知
       flag、局限类别与 flag 类别不一致分别记为阻断与提醒。
    5. 覆盖度复算：四类覆盖数、局限完整数、必问项自答数、激活 flag 吸收数、
       证据使用率、引用密度、严重度加权和、总完整率全部由输入重算；分母与
       分子都写进结构化产物，验收时用同一函数在产物上重跑一遍并逐字段比对。
    6. 三份真实核验：局限记录串成 SHA-256 哈希链并独立重算比对；用同一份
       输入重跑完整分析，逐字段比对条数、类别、完整率与链头；再做四个
       「故意破坏」探针（删整类局限 / 清空证据引用 / 清空答句 / 取消 flag
       吸收），证明四类阻断检测器确实会触发，而不是永远返回"合格"。
    7. 多格式渲染：主产物局限性章节稿（Markdown，四类各一节 + 证据绑定表 +
       必问项自答表 + flag 归并表 + 复核血缘）+ 覆盖矩阵 JSON + 证据绑定 CSV +
       必问项自答审计 JSONL（带哈希链）+ 自测记录 + 核验记录。

它明确不做、也绝不伪装做的事：
    * 不替研究者生成任何局限陈述、影响判断或缓解措施；所有正文内容都来自
      输入记录，程序只做分类、计数、绑定校验与覆盖度计算；
    * 不把"四类都写了"说成"局限分析充分"，也不把格式合规说成论证成立；
    * 不在代码正文里写死任何研究缺陷、样本规模、版本号或方向性措辞；
    * 不把合成自检材料当作科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把缺失的上游步骤（072/074/075）当作失败：可用则登记，不可用如实记因；
    * 不把编号不小于本步的步骤当作上游读取；
    * 缺输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 077_limitations_section/s077_limitations_section.py --self-test
    python 077_limitations_section/s077_limitations_section.py --selftest
    python -m research_agent run 077 --selftest
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（077_limitations_section/），不是 Python 包。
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
# 0. 常量、编译期正则与允许的枚举（方法学阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 77
SLUG = "limitations_section"

INPUT_NAME = "077_input"

ARTIFACT_MAIN = "077_limitations.md"
ARTIFACT_MATRIX = "077_coverage_matrix.json"
ARTIFACT_BINDINGS = "077_evidence_bindings.csv"
ARTIFACT_QA = "077_reviewer_qa.jsonl"
ARTIFACT_SELFTEST = "077_self_test.json"
ARTIFACT_VERIFICATION = "077_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 四类局限是固定枚举：缺任何一类即不满足本步验收。
CATEGORY_SAMPLE = "sample"
CATEGORY_SCOPE = "scope"
CATEGORY_SUBJECTIVITY = "subjectivity"
CATEGORY_VERSION = "version_dependency"
CATEGORIES = (
    CATEGORY_SAMPLE,
    CATEGORY_SCOPE,
    CATEGORY_SUBJECTIVITY,
    CATEGORY_VERSION,
)
CATEGORY_LABELS = {
    CATEGORY_SAMPLE: "样本局限",
    CATEGORY_SCOPE: "范围局限",
    CATEGORY_SUBJECTIVITY: "主观性局限",
    CATEGORY_VERSION: "版本依赖局限",
}
CATEGORY_SHORT = {
    CATEGORY_SAMPLE: "样本",
    CATEGORY_SCOPE: "范围",
    CATEGORY_SUBJECTIVITY: "主观性",
    CATEGORY_VERSION: "版本依赖",
}

# 类别措辞标记：只用于提醒级 lint（局限正文是否真的在谈该类别），不阻断。
CATEGORY_MARKERS = {
    CATEGORY_SAMPLE: ("样本", "抽样", "代表性", "纳入", "排除", "招募",
                      "sample", "sampling"),
    CATEGORY_SCOPE: ("范围", "外推", "推广", "边界", "条件", "场景", "人群",
                     "scope", "generali"),
    CATEGORY_SUBJECTIVITY: ("主观", "判断", "评分", "编码", "一致性", "解释",
                            "偏见", "subjectiv", "bias"),
    CATEGORY_VERSION: ("版本", "依赖", "环境", "工具链", "库", "软件",
                       "version", "dependency", "release"),
}

# 严重度（方法学分级），权重用于类别层面的加权和。
SEVERITIES = ("high", "medium", "low")
SEVERITY_WEIGHTS = {"high": 3, "medium": 2, "low": 1}
SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}

# 违规严重级别：blocking 使整步不合格，warning 只登记不阻断。
SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_RANK = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# 违规代码（机器可读；渲染与验收都按代码核对）。
CODE_NO_LIMITATIONS = "NO_LIMITATIONS"
CODE_CATEGORY_MISSING = "CATEGORY_MISSING"
CODE_CATEGORY_INVALID = "CATEGORY_INVALID"
CODE_LIMITATION_TEXT_EMPTY = "LIMITATION_TEXT_EMPTY"
CODE_IMPACT_MISSING = "IMPACT_MISSING"
CODE_MITIGATION_MISSING = "MITIGATION_MISSING"
CODE_SEVERITY_INVALID = "SEVERITY_INVALID"
CODE_EVIDENCE_MISSING = "EVIDENCE_MISSING"
CODE_EVIDENCE_UNKNOWN = "EVIDENCE_UNKNOWN"
CODE_EVIDENCE_UNUSED = "EVIDENCE_UNUSED"
CODE_FLAG_UNKNOWN = "FLAG_UNKNOWN"
CODE_FLAG_EVIDENCE_UNKNOWN = "FLAG_EVIDENCE_UNKNOWN"
CODE_FLAG_UNABSORBED = "FLAG_UNABSORBED"
CODE_FLAG_CATEGORY_MISMATCH = "FLAG_CATEGORY_MISMATCH"
CODE_QUESTION_UNANSWERED = "QUESTION_UNANSWERED"
CODE_QUESTION_ANSWER_TOO_SHORT = "QUESTION_ANSWER_TOO_SHORT"
CODE_QUESTION_LIMITATION_MISSING = "QUESTION_LIMITATION_MISSING"
CODE_QUESTION_LIMITATION_UNKNOWN = "QUESTION_LIMITATION_UNKNOWN"
CODE_QUESTION_EVIDENCE_MISSING = "QUESTION_EVIDENCE_MISSING"
CODE_QUESTION_EVIDENCE_UNKNOWN = "QUESTION_EVIDENCE_UNKNOWN"
CODE_QUESTION_DUPLICATE = "QUESTION_DUPLICATE"
CODE_LIMITATION_DUPLICATE = "LIMITATION_DUPLICATE"
CODE_CATEGORY_MARKER_MISSING = "CATEGORY_MARKER_MISSING"
CODE_COMPLETENESS_BELOW_TARGET = "COMPLETENESS_BELOW_TARGET"

DEFAULT_CONFIG: dict[str, Any] = {
    "min_limitations_per_category": 1,
    "min_evidence_per_limitation": 1,
    "min_answer_chars": 12,
    "min_statement_chars": 6,
    "min_impact_chars": 4,
    "duplicate_statement_jaccard": 0.90,
    "min_completeness_ratio": 1.0,
}

# 报告固定章节（顺序即编号）。
DOC_SECTIONS = (
    "口径与覆盖总览",
    "样本局限",
    "范围局限",
    "主观性局限",
    "版本依赖局限",
    "证据绑定表",
    "审稿人必问项自答",
    "研究 flag 归并情况",
    "复核与数据血缘",
)

REQUIRED_CATEGORY_SECTIONS = tuple(CATEGORY_LABELS[c] for c in CATEGORIES)

BINDING_FIELDS = (
    "limitation_id", "category", "severity", "evidence_id",
    "evidence_source_step", "evidence_locator", "evidence_kind",
    "evidence_description",
)

QA_FIELDS = (
    "question_id", "priority", "question", "answer_chars", "limitation_ids",
    "evidence_ids", "status", "answer_sha256", "prev_hash", "record_hash",
)

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
WORKSPACE_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")
NUMERIC_TOKEN_RE = re.compile(
    r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
VERSION_TOKEN_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b")

# 可选上游步骤：本步规格输入为 072/074/075，全部按可选读取。
DEFAULT_UPSTREAM_TARGETS = (72, 74, 75)


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class LimitationsInputError(ValueError):
    """077_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class CategoryCoverageError(ValueError):
    """四类覆盖不成立（缺类 / 类别非法 / 权重不可计算）。"""


class EvidenceBindingError(ValueError):
    """证据绑定非法（未引用 / 引用未知 / 绑定表与登记表不一致）。"""


class ReviewerAnswerError(ValueError):
    """审稿人必问项自答非法（缺答句 / 未回指局限 / 引用未知证据）。"""


class LimitationStructureError(RuntimeError):
    """局限结构存在阻断级缺陷，整步判定不合格（携带全部违规记录）。"""

    def __init__(self, message: str,
                 violations: Sequence["Violation"] | None = None) -> None:
        super().__init__(message)
        self.violations: list[Violation] = list(violations or [])

    def codes(self) -> list[str]:
        return sorted({v.code for v in self.violations
                       if v.severity == SEVERITY_BLOCKING})


class CoverageRecomputeError(RuntimeError):
    """独立第二遍重算与首次结果不一致，属于程序错误。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


def _as_optional_int(raw: Any) -> int | None:
    """把 JSON 可表示的值转为整数或 None；布尔与不可解析值一律视为缺失。"""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def _as_str_list(raw: Any) -> list[str]:
    """把标量/列表统一成去空白的字符串列表，保持输入顺序。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        return [text] if text else []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def _as_bool(raw: Any, *, default: bool = False) -> bool:
    """宽松布尔解析：只接受明确的真/假书写，其余回落到默认值。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return bool(raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in ("1", "true", "yes", "y", "active", "on", "是", "启用"):
            return True
        if text in ("0", "false", "no", "n", "inactive", "off", "否", "关闭"):
            return False
    return default


def _as_float(raw: Any, *, default: float = 0.0) -> float:
    if raw is None or isinstance(raw, bool):
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return default
    return value if math.isfinite(value) else default


@dataclass
class EvidenceItem:
    """一条证据登记：指向某上游步骤产物中的具体位置。"""

    evidence_id: str
    source_step: int | None = None
    locator: str = ""
    kind: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_step": self.source_step,
            "locator": self.locator,
            "kind": self.kind,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EvidenceItem":
        return cls(
            evidence_id=str(payload.get("evidence_id", "")).strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            locator=str(payload.get("locator") or ""),
            kind=str(payload.get("kind") or ""),
            description=str(payload.get("description") or ""),
        )


@dataclass
class Limitation:
    """一条局限性记录：类别 + 陈述 + 影响 + 证据 + 缓解 + 残余风险。"""

    limitation_id: str
    category: str = ""
    statement: str = ""
    impact: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    mitigation: str = ""
    residual_risk: str = ""
    severity: str = ""
    source_step: int | None = None
    flag_ids: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "limitation_id": self.limitation_id,
            "category": self.category,
            "category_label": CATEGORY_LABELS.get(self.category, ""),
            "statement": self.statement,
            "impact": self.impact,
            "evidence_ids": list(self.evidence_ids),
            "mitigation": self.mitigation,
            "residual_risk": self.residual_risk,
            "severity": self.severity,
            "severity_label": SEVERITY_LABELS.get(self.severity, ""),
            "source_step": self.source_step,
            "flag_ids": list(self.flag_ids),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Limitation":
        return cls(
            limitation_id=str(payload.get("limitation_id", "")).strip(),
            category=str(payload.get("category") or "").strip(),
            statement=str(payload.get("statement") or ""),
            impact=str(payload.get("impact") or ""),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            mitigation=str(payload.get("mitigation") or ""),
            residual_risk=str(payload.get("residual_risk") or ""),
            severity=str(payload.get("severity") or "").strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            flag_ids=_as_str_list(payload.get("flag_ids")),
            note=str(payload.get("note") or ""),
        )

    def weight(self) -> int:
        """严重度权重；非法严重度按 0 计（同时会被登记为阻断违规）。"""
        return int(SEVERITY_WEIGHTS.get(self.severity, 0))

    def combined_text(self) -> str:
        """陈述 + 影响 + 缓解 + 残余风险，用于类别措辞 lint 与重复度计算。"""
        return " ".join(part for part in (self.statement, self.impact,
                                          self.mitigation, self.residual_risk)
                        if part)


@dataclass
class FlagRecord:
    """一条研究 flag：来自上游步骤的提醒账本条目，可被局限吸收。"""

    flag_id: str
    source_step: int | None = None
    category: str = ""
    severity: str = ""
    statement: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    active: bool = True
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "flag_id": self.flag_id,
            "source_step": self.source_step,
            "category": self.category,
            "category_label": CATEGORY_LABELS.get(self.category, ""),
            "severity": self.severity,
            "severity_label": SEVERITY_LABELS.get(self.severity, ""),
            "statement": self.statement,
            "evidence_ids": list(self.evidence_ids),
            "active": bool(self.active),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FlagRecord":
        return cls(
            flag_id=str(payload.get("flag_id", "")).strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            category=str(payload.get("category") or "").strip(),
            severity=str(payload.get("severity") or "").strip(),
            statement=str(payload.get("statement") or ""),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            active=_as_bool(payload.get("active"), default=True),
            note=str(payload.get("note") or ""),
        )


@dataclass
class ReviewerQuestion:
    """一条审稿人必问项：问题 + 自答 + 回指局限 + 引用证据。"""

    question_id: str
    question: str = ""
    answer: str = ""
    limitation_ids: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    priority: str = "medium"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "question": self.question,
            "answer": self.answer,
            "limitation_ids": list(self.limitation_ids),
            "evidence_ids": list(self.evidence_ids),
            "priority": self.priority,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewerQuestion":
        return cls(
            question_id=str(payload.get("question_id", "")).strip(),
            question=str(payload.get("question") or ""),
            answer=str(payload.get("answer") or ""),
            limitation_ids=_as_str_list(payload.get("limitation_ids")),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            priority=str(payload.get("priority") or "medium").strip(),
            note=str(payload.get("note") or ""),
        )


@dataclass
class CategoryCoverage:
    """单类局限的覆盖结果（类别固定，数值全部由输入重算）。"""

    category: str
    limitation_count: int = 0
    limitation_ids: list[str] = field(default_factory=list)
    weighted_severity: int = 0
    citation_count: int = 0
    covered: bool = False
    target: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "category_label": CATEGORY_LABELS.get(self.category, ""),
            "limitation_count": int(self.limitation_count),
            "limitation_ids": list(self.limitation_ids),
            "weighted_severity": int(self.weighted_severity),
            "citation_count": int(self.citation_count),
            "covered": bool(self.covered),
            "target": int(self.target),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CategoryCoverage":
        return cls(
            category=str(payload.get("category", "")),
            limitation_count=int(payload.get("limitation_count", 0) or 0),
            limitation_ids=_as_str_list(payload.get("limitation_ids")),
            weighted_severity=int(payload.get("weighted_severity", 0) or 0),
            citation_count=int(payload.get("citation_count", 0) or 0),
            covered=bool(payload.get("covered", False)),
            target=int(payload.get("target", 1) or 1),
        )


@dataclass
class CoverageSummary:
    """覆盖度总账：每个数字都可从产物记录独立重算。"""

    category_total: int = 0
    categories_covered: int = 0
    category_ratio: float = 0.0
    min_per_category: int = 1
    limitation_total: int = 0
    limitation_complete: int = 0
    limitation_ratio: float = 0.0
    question_total: int = 0
    question_answered: int = 0
    question_ratio: float = 0.0
    flag_total: int = 0
    flag_active: int = 0
    flag_absorbed: int = 0
    flag_ratio: float = 0.0
    evidence_total: int = 0
    evidence_used: int = 0
    evidence_utilization: float = 0.0
    citation_total: int = 0
    evidence_density: float = 0.0
    weighted_severity: int = 0
    completeness_ratio: float = 0.0
    target_ratio: float = 1.0
    meets_target: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "category_total": int(self.category_total),
            "categories_covered": int(self.categories_covered),
            "category_ratio": float(self.category_ratio),
            "min_per_category": int(self.min_per_category),
            "limitation_total": int(self.limitation_total),
            "limitation_complete": int(self.limitation_complete),
            "limitation_ratio": float(self.limitation_ratio),
            "question_total": int(self.question_total),
            "question_answered": int(self.question_answered),
            "question_ratio": float(self.question_ratio),
            "flag_total": int(self.flag_total),
            "flag_active": int(self.flag_active),
            "flag_absorbed": int(self.flag_absorbed),
            "flag_ratio": float(self.flag_ratio),
            "evidence_total": int(self.evidence_total),
            "evidence_used": int(self.evidence_used),
            "evidence_utilization": float(self.evidence_utilization),
            "citation_total": int(self.citation_total),
            "evidence_density": float(self.evidence_density),
            "weighted_severity": int(self.weighted_severity),
            "completeness_ratio": float(self.completeness_ratio),
            "target_ratio": float(self.target_ratio),
            "meets_target": bool(self.meets_target),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageSummary":
        return cls(
            category_total=int(payload.get("category_total", 0) or 0),
            categories_covered=int(payload.get("categories_covered", 0) or 0),
            category_ratio=_as_float(payload.get("category_ratio")),
            min_per_category=int(payload.get("min_per_category", 1) or 1),
            limitation_total=int(payload.get("limitation_total", 0) or 0),
            limitation_complete=int(payload.get("limitation_complete", 0) or 0),
            limitation_ratio=_as_float(payload.get("limitation_ratio")),
            question_total=int(payload.get("question_total", 0) or 0),
            question_answered=int(payload.get("question_answered", 0) or 0),
            question_ratio=_as_float(payload.get("question_ratio")),
            flag_total=int(payload.get("flag_total", 0) or 0),
            flag_active=int(payload.get("flag_active", 0) or 0),
            flag_absorbed=int(payload.get("flag_absorbed", 0) or 0),
            flag_ratio=_as_float(payload.get("flag_ratio")),
            evidence_total=int(payload.get("evidence_total", 0) or 0),
            evidence_used=int(payload.get("evidence_used", 0) or 0),
            evidence_utilization=_as_float(payload.get("evidence_utilization")),
            citation_total=int(payload.get("citation_total", 0) or 0),
            evidence_density=_as_float(payload.get("evidence_density")),
            weighted_severity=int(payload.get("weighted_severity", 0) or 0),
            completeness_ratio=_as_float(payload.get("completeness_ratio")),
            target_ratio=_as_float(payload.get("target_ratio"), default=1.0),
            meets_target=bool(payload.get("meets_target", False)),
        )


@dataclass
class Violation:
    """一条结构缺陷记录：blocking 使整步不合格，warning 只登记。"""

    code: str
    severity: str
    subject_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject_id": self.subject_id,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Violation":
        return cls(
            code=str(payload.get("code", "")),
            severity=str(payload.get("severity", SEVERITY_WARNING)),
            subject_id=str(payload.get("subject_id", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class LimitationBundle:
    """一次局限性分析的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any]
    evidence: list[EvidenceItem] = field(default_factory=list)
    limitations: list[Limitation] = field(default_factory=list)
    flags: list[FlagRecord] = field(default_factory=list)
    questions: list[ReviewerQuestion] = field(default_factory=list)
    categories: list[CategoryCoverage] = field(default_factory=list)
    coverage: CoverageSummary = field(default_factory=CoverageSummary)
    violations: list[Violation] = field(default_factory=list)
    chain_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "evidence": [e.to_dict() for e in self.evidence],
            "limitations": [l.to_dict() for l in self.limitations],
            "flags": [f.to_dict() for f in self.flags],
            "questions": [q.to_dict() for q in self.questions],
            "categories": [c.to_dict() for c in self.categories],
            "coverage": self.coverage.to_dict(),
            "violations": [v.to_dict() for v in self.violations],
            "chain_check": dict(self.chain_check),
            "recompute_check": dict(self.recompute_check),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LimitationBundle":
        return cls(
            config=dict(payload.get("config", {})),
            evidence=[EvidenceItem.from_dict(x)
                      for x in payload.get("evidence", [])
                      if isinstance(x, Mapping)],
            limitations=[Limitation.from_dict(x)
                         for x in payload.get("limitations", [])
                         if isinstance(x, Mapping)],
            flags=[FlagRecord.from_dict(x)
                   for x in payload.get("flags", [])
                   if isinstance(x, Mapping)],
            questions=[ReviewerQuestion.from_dict(x)
                       for x in payload.get("questions", [])
                       if isinstance(x, Mapping)],
            categories=[CategoryCoverage.from_dict(x)
                        for x in payload.get("categories", [])
                        if isinstance(x, Mapping)],
            coverage=CoverageSummary.from_dict(payload.get("coverage", {})),
            violations=[Violation.from_dict(x)
                        for x in payload.get("violations", [])
                        if isinstance(x, Mapping)],
            chain_check=dict(payload.get("chain_check", {})),
            recompute_check=dict(payload.get("recompute_check", {})),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
        )

    def blocking(self) -> list[Violation]:
        return [v for v in self.violations
                if v.severity == SEVERITY_BLOCKING]

    def warnings(self) -> list[Violation]:
        return [v for v in self.violations
                if v.severity == SEVERITY_WARNING]


# ---------------------------------------------------------------------------
# 3. 文本、序列化与计数内核（全部本文件内联实现）
# ---------------------------------------------------------------------------


def normalize_text(text: Any) -> str:
    """空白折叠 + NFKC 归一；只做书写层面的清理，不改动语义。"""
    if text is None:
        return ""
    folded = unicodedata.normalize("NFKC", str(text))
    return " ".join(folded.split())


def normalize_token(text: Any) -> str:
    """编号规范化：去空白与常见分隔符后小写，用于编号比较。"""
    folded = normalize_text(text).lower()
    return WORKSPACE_RE.sub("", folded)


def display_text(text: Any) -> str:
    """展示用清理：只折叠空白，不做 NFKC，避免把中文标点改写成半角。"""
    if text is None:
        return ""
    return " ".join(str(text).split())


def canonical_json(obj: Any) -> str:
    """固定键序、固定分隔符的确定性 JSON（用于哈希，不用于展示）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(str(x) for x in value)
    if isinstance(value, _Path):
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


def token_set(text: Any) -> set[str]:
    """切成拉丁词与单字中文的记号集合，用于重复度计算。"""
    return {token.lower() for token in TOKEN_RE.findall(str(text or ""))}


def jaccard(left: Any, right: Any) -> float:
    """两段文本的记号 Jaccard 相似度；两侧皆空时返回 0.0。"""
    a = token_set(left)
    b = token_set(right)
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def nearest_identifier(target: str, candidates: Iterable[str]) -> str:
    """在候选编号中找编辑距离最小者（用于提示疑似编号笔误）。"""
    best = ""
    best_distance: int | None = None
    for candidate in candidates:
        distance = levenshtein(normalize_token(target),
                               normalize_token(candidate))
        if best_distance is None or distance < best_distance:
            best, best_distance = candidate, distance
    return best if best_distance is not None and best_distance <= 2 else ""


def parse_number(raw: Any) -> float | None:
    """解析有限数值；带百分号的书写按比例折算，非数值返回 None。"""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return value if math.isfinite(value) else None
    text = normalize_text(raw)
    if NUMERIC_TOKEN_RE.match(text):
        value = float(text)
        return value if math.isfinite(value) else None
    if text.endswith("%"):
        stem = text[:-1].strip()
        if NUMERIC_TOKEN_RE.match(stem):
            value = float(stem) / 100.0
            return value if math.isfinite(value) else None
    return None


def text_length(text: Any) -> int:
    """去空白折叠后的字符数（中文按字计，用于答句长度门槛）。"""
    return len(normalize_text(text))


def category_markers_in(text: Any, category: str) -> list[str]:
    """返回文本中出现的该类别措辞标记（去重、保持词表顺序）。"""
    body = normalize_text(text).lower()
    markers = CATEGORY_MARKERS.get(category, ())
    return [marker for marker in markers if marker.lower() in body]


def has_version_token(text: Any) -> bool:
    """是否出现形如 1.2 / v2.0.1 的版本号书写。"""
    return bool(VERSION_TOKEN_RE.search(normalize_text(text)))


def severity_weight(value: Any) -> int:
    """严重度权重查表；未知值返回 0（调用方应同时登记违规）。"""
    return int(SEVERITY_WEIGHTS.get(str(value), 0))


def safe_ratio(numerator: int, denominator: int) -> float:
    """真实比值；分母为 0 时返回 0.0，不臆造 1.0。"""
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def round_floats(obj: Any, *, digits: int = 12) -> Any:
    """递归四舍五入浮点，消除跨语言序列化造成的哈希抖动。"""
    if isinstance(obj, float):
        return round(obj, digits) if math.isfinite(obj) else None
    if isinstance(obj, Mapping):
        return {str(k): round_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [round_floats(v, digits=digits) for v in obj]
    return obj


class DisjointSet:
    """并查集：路径压缩 + 按秩合并，用于局限与 flag 的连通性统计。"""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}
        self._rank: dict[str, int] = {}

    def add(self, item: str) -> None:
        if item not in self._parent:
            self._parent[item] = item
            self._rank[item] = 0

    def find(self, item: str) -> str:
        if item not in self._parent:
            self.add(item)
            return item
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            nxt = self._parent[item]
            self._parent[item] = root
            item = nxt
        return root

    def union(self, left: str, right: str) -> bool:
        root_a = self.find(left)
        root_b = self.find(right)
        if root_a == root_b:
            return False
        rank_a = self._rank.get(root_a, 0)
        rank_b = self._rank.get(root_b, 0)
        if rank_a < rank_b:
            root_a, root_b = root_b, root_a
        self._parent[root_b] = root_a
        if rank_a == rank_b:
            self._rank[root_a] = rank_a + 1
        return True

    def component_count(self) -> int:
        return len({self.find(item) for item in self._parent})

    def component_sizes(self) -> list[int]:
        buckets: dict[str, int] = {}
        for item in self._parent:
            root = self.find(item)
            buckets[root] = buckets.get(root, 0) + 1
        return sorted(buckets.values(), reverse=True)

    def groups(self) -> list[list[str]]:
        buckets: dict[str, list[str]] = {}
        for item in self._parent:
            buckets.setdefault(self.find(item), []).append(item)
        return [sorted(items) for _, items in sorted(buckets.items())]


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in DEFAULT_CONFIG:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_limitations_per_category", "min_evidence_per_limitation",
                "min_answer_chars", "min_statement_chars",
                "min_impact_chars"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError, OverflowError) as exc:
            raise LimitationsInputError(f"{key} 必须是整数") from exc
        if config[key] < 1:
            raise LimitationsInputError(f"{key} 至少为 1")
    config["duplicate_statement_jaccard"] = _as_float(
        config["duplicate_statement_jaccard"])
    config["min_completeness_ratio"] = _as_float(
        config["min_completeness_ratio"])
    if not (0.0 < config["duplicate_statement_jaccard"] <= 1.0):
        raise LimitationsInputError(
            "duplicate_statement_jaccard 必须位于 (0,1]")
    if not (0.0 <= config["min_completeness_ratio"] <= 1.0):
        raise LimitationsInputError(
            "min_completeness_ratio 必须位于 [0,1]")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    overrides = {
        "min_limitations_per_category": ctx.config_value(
            "limitations_min_per_category", None),
        "min_answer_chars": ctx.config_value(
            "limitations_min_answer_chars", None),
        "min_completeness_ratio": ctx.config_value(
            "limitations_min_completeness_ratio", None),
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
    config["min_limitations_per_category"] = int(
        config["min_limitations_per_category"])
    config["min_answer_chars"] = int(config["min_answer_chars"])
    config["min_completeness_ratio"] = float(config["min_completeness_ratio"])
    if config["min_limitations_per_category"] < 1:
        raise LimitationsInputError("min_limitations_per_category 至少为 1")
    if config["min_answer_chars"] < 1:
        raise LimitationsInputError("min_answer_chars 至少为 1")
    if not (0.0 <= config["min_completeness_ratio"] <= 1.0):
        raise LimitationsInputError(
            "min_completeness_ratio 必须位于 [0,1]")
    return config


# ---------------------------------------------------------------------------
# 4. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Mapping[str, Any]]:
    """取一个必填的对象列表；缺字段/类型不符立即抛输入异常。"""
    raw = payload.get(key)
    if raw is None:
        raise LimitationsInputError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise LimitationsInputError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise LimitationsInputError(
                f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise LimitationsInputError(f"{where} 编号非法：{value!r}")


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_token(getattr(item, attr))
        if not key:
            raise LimitationsInputError(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise LimitationsInputError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}")
        seen[key] = index


def parse_evidence(payload: Mapping[str, Any]) -> list[EvidenceItem]:
    rows = _require_list(payload, "evidence", where="077_input")
    evidence = [EvidenceItem.from_dict(row) for row in rows]
    for index, item in enumerate(evidence):
        _check_identifier(item.evidence_id, where=f"证据第 {index + 1} 条")
    _check_unique(evidence, "evidence_id", where="证据登记表")
    return evidence


def parse_limitations(payload: Mapping[str, Any]) -> list[Limitation]:
    rows = _require_list(payload, "limitations", where="077_input")
    limitations = [Limitation.from_dict(row) for row in rows]
    for index, item in enumerate(limitations):
        _check_identifier(item.limitation_id, where=f"局限第 {index + 1} 条")
    _check_unique(limitations, "limitation_id", where="局限清单")
    return limitations


def parse_flags(payload: Mapping[str, Any]) -> list[FlagRecord]:
    rows = _require_list(payload, "flags", where="077_input")
    flags = [FlagRecord.from_dict(row) for row in rows]
    for index, item in enumerate(flags):
        _check_identifier(item.flag_id, where=f"flag 第 {index + 1} 条")
    _check_unique(flags, "flag_id", where="flag 账本")
    return flags


def parse_questions(payload: Mapping[str, Any]) -> list[ReviewerQuestion]:
    rows = _require_list(payload, "reviewer_questions", where="077_input")
    questions = [ReviewerQuestion.from_dict(row) for row in rows]
    for index, item in enumerate(questions):
        _check_identifier(item.question_id, where=f"必问项第 {index + 1} 条")
    _check_unique(questions, "question_id", where="必问项清单")
    return questions


def index_by(items: Iterable[Any], attr: str) -> dict[str, Any]:
    """按规范化编号建索引；调用前应已保证编号唯一。"""
    out: dict[str, Any] = {}
    for item in items:
        out[normalize_token(getattr(item, attr))] = item
    return out


# ---------------------------------------------------------------------------
# 5. 违规检查内核：四类覆盖 / 证据绑定 / 必问项自答 / flag 归并 / 重复度
# ---------------------------------------------------------------------------


def count_by_category(limitations: Sequence[Limitation]) -> dict[str, int]:
    """按固定枚举统计局限条数；未知类别单独归到 __unknown__。"""
    counts: dict[str, int] = {category: 0 for category in CATEGORIES}
    for limitation in limitations:
        key = limitation.category
        if key in counts:
            counts[key] += 1
        else:
            counts["__unknown__"] = counts.get("__unknown__", 0) + 1
    return counts


def check_categories(limitations: Sequence[Limitation],
                     config: Mapping[str, Any]) -> list[Violation]:
    """四类必须全部达到下限；缺类或类别非法均为阻断项。"""
    violations: list[Violation] = []
    if not limitations:
        violations.append(Violation(
            code=CODE_NO_LIMITATIONS, severity=SEVERITY_BLOCKING,
            subject_id="limitations",
            detail="局限清单为空，四类覆盖无从谈起"))
        return violations
    target = int(config.get("min_limitations_per_category", 1))
    counts = count_by_category(limitations)
    for category in CATEGORIES:
        actual = counts.get(category, 0)
        if actual < target:
            violations.append(Violation(
                code=CODE_CATEGORY_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=category,
                detail=(f"{CATEGORY_LABELS[category]}只有 {actual} 条，"
                        f"低于下限 {target} 条")))
    for limitation in limitations:
        if limitation.category not in CATEGORIES:
            hint = nearest_identifier(limitation.category, CATEGORIES)
            violations.append(Violation(
                code=CODE_CATEGORY_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=limitation.limitation_id,
                detail=(f"局限 {limitation.limitation_id} 的类别 "
                        f"{limitation.category!r} 不在四类枚举内"
                        + (f"（疑似 {hint}）" if hint else ""))))
    return violations


def check_limitation_fields(limitations: Sequence[Limitation],
                            evidence_index: Mapping[str, Any],
                            config: Mapping[str, Any]) -> list[Violation]:
    """逐条核对陈述长度、影响、缓解、严重度与证据引用存在性。"""
    violations: list[Violation] = []
    min_statement = int(config.get("min_statement_chars", 6))
    min_impact = int(config.get("min_impact_chars", 4))
    min_evidence = int(config.get("min_evidence_per_limitation", 1))
    for limitation in limitations:
        subject = limitation.limitation_id
        if text_length(limitation.statement) < min_statement:
            violations.append(Violation(
                code=CODE_LIMITATION_TEXT_EMPTY, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"局限 {subject} 的陈述仅 "
                        f"{text_length(limitation.statement)} 字，"
                        f"低于下限 {min_statement} 字")))
        if text_length(limitation.impact) < min_impact:
            violations.append(Violation(
                code=CODE_IMPACT_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"局限 {subject} 未说明影响（仅 "
                        f"{text_length(limitation.impact)} 字）")))
        if not normalize_text(limitation.mitigation):
            violations.append(Violation(
                code=CODE_MITIGATION_MISSING, severity=SEVERITY_WARNING,
                subject_id=subject,
                detail=f"局限 {subject} 未登记缓解措施"))
        if limitation.severity not in SEVERITIES:
            violations.append(Violation(
                code=CODE_SEVERITY_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"局限 {subject} 的严重度 "
                        f"{limitation.severity!r} 非法")))
        if len(limitation.evidence_ids) < min_evidence:
            violations.append(Violation(
                code=CODE_EVIDENCE_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"局限 {subject} 引用证据 {len(limitation.evidence_ids)}"
                        f" 条，低于下限 {min_evidence} 条")))
        for evidence_id in limitation.evidence_ids:
            if normalize_token(evidence_id) not in evidence_index:
                hint = nearest_identifier(
                    evidence_id,
                    [getattr(item, "evidence_id", "")
                     for item in evidence_index.values()])
                violations.append(Violation(
                    code=CODE_EVIDENCE_UNKNOWN, severity=SEVERITY_BLOCKING,
                    subject_id=subject,
                    detail=(f"局限 {subject} 引用未登记证据 "
                            f"{evidence_id!r}"
                            + (f"（疑似 {hint} 的编号笔误）" if hint else ""))))
    return violations


def check_evidence_usage(evidence: Sequence[EvidenceItem],
                         limitations: Sequence[Limitation],
                         questions: Sequence[ReviewerQuestion]) \
        -> list[Violation]:
    """未被任何局限或必问项引用的证据登记为提醒（不阻断）。"""
    used = {normalize_token(eid) for limitation in limitations
            for eid in limitation.evidence_ids}
    used |= {normalize_token(eid) for question in questions
             for eid in question.evidence_ids}
    violations: list[Violation] = []
    for item in evidence:
        if normalize_token(item.evidence_id) not in used:
            violations.append(Violation(
                code=CODE_EVIDENCE_UNUSED, severity=SEVERITY_WARNING,
                subject_id=item.evidence_id,
                detail=(f"证据 {item.evidence_id} 未被任何局限或必问项引用，"
                        "需确认是否漏写或多余登记")))
    return violations


def check_flags(flags: Sequence[FlagRecord],
                limitations: Sequence[Limitation],
                evidence_index: Mapping[str, Any]) -> list[Violation]:
    """激活 flag 必须被吸收；局限引用未知 flag 阻断；类别不一致提醒。"""
    violations: list[Violation] = []
    flag_index = index_by(flags, "flag_id")
    referenced: dict[str, list[str]] = {}
    for limitation in limitations:
        for flag_id in limitation.flag_ids:
            key = normalize_token(flag_id)
            if key not in flag_index:
                hint = nearest_identifier(
                    flag_id, [f.flag_id for f in flags])
                violations.append(Violation(
                    code=CODE_FLAG_UNKNOWN, severity=SEVERITY_BLOCKING,
                    subject_id=limitation.limitation_id,
                    detail=(f"局限 {limitation.limitation_id} 引用未知 flag "
                            f"{flag_id!r}"
                            + (f"（疑似 {hint} 的编号笔误）" if hint else ""))))
                continue
            referenced.setdefault(key, []).append(limitation.limitation_id)
    for flag in flags:
        key = normalize_token(flag.flag_id)
        if flag.category and flag.category not in CATEGORIES:
            violations.append(Violation(
                code=CODE_FLAG_CATEGORY_MISMATCH, severity=SEVERITY_WARNING,
                subject_id=flag.flag_id,
                detail=(f"flag {flag.flag_id} 的类别 {flag.category!r} "
                        "不在四类枚举内，无法映射到局限章节")))
        for evidence_id in flag.evidence_ids:
            if normalize_token(evidence_id) not in evidence_index:
                violations.append(Violation(
                    code=CODE_FLAG_EVIDENCE_UNKNOWN,
                    severity=SEVERITY_WARNING,
                    subject_id=flag.flag_id,
                    detail=(f"flag {flag.flag_id} 引用的证据 "
                            f"{evidence_id!r} 未在证据登记表中")))
        if flag.active and key not in referenced:
            violations.append(Violation(
                code=CODE_FLAG_UNABSORBED, severity=SEVERITY_BLOCKING,
                subject_id=flag.flag_id,
                detail=(f"激活 flag {flag.flag_id} 未被任何局限通过 "
                        "flag_ids 吸收，局限章节漏项")))
        for limitation_id in referenced.get(key, []):
            limitation = next((item for item in limitations
                               if normalize_token(item.limitation_id)
                               == normalize_token(limitation_id)), None)
            if limitation is None:
                continue
            if flag.category in CATEGORIES \
                    and limitation.category in CATEGORIES \
                    and flag.category != limitation.category:
                violations.append(Violation(
                    code=CODE_FLAG_CATEGORY_MISMATCH,
                    severity=SEVERITY_WARNING,
                    subject_id=limitation.limitation_id,
                    detail=(f"局限 {limitation.limitation_id} 的类别 "
                            f"{limitation.category} 与所吸收 flag "
                            f"{flag.flag_id} 的类别 {flag.category} 不一致")))
    return violations


def check_reviewer_questions(questions: Sequence[ReviewerQuestion],
                             limitations: Sequence[Limitation],
                             evidence_index: Mapping[str, Any],
                             config: Mapping[str, Any]) -> list[Violation]:
    """每个必问项必须有足够长的答句、回指已登记局限、引用已登记证据。"""
    violations: list[Violation] = []
    if not questions:
        violations.append(Violation(
            code=CODE_QUESTION_UNANSWERED, severity=SEVERITY_BLOCKING,
            subject_id="reviewer_questions",
            detail="审稿人必问项清单为空，无法完成先自答"))
        return violations
    limitation_index = index_by(limitations, "limitation_id")
    min_answer = int(config.get("min_answer_chars", 12))
    for question in questions:
        subject = question.question_id
        answer_chars = text_length(question.answer)
        if answer_chars == 0:
            violations.append(Violation(
                code=CODE_QUESTION_UNANSWERED, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=f"必问项 {subject} 没有答句"))
        elif answer_chars < min_answer:
            violations.append(Violation(
                code=CODE_QUESTION_ANSWER_TOO_SHORT,
                severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"必问项 {subject} 的答句 {answer_chars} 字，"
                        f"低于下限 {min_answer} 字")))
        if not question.limitation_ids:
            violations.append(Violation(
                code=CODE_QUESTION_LIMITATION_MISSING,
                severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=f"必问项 {subject} 未回指任何局限条目"))
        for limitation_id in question.limitation_ids:
            if normalize_token(limitation_id) not in limitation_index:
                hint = nearest_identifier(
                    limitation_id,
                    [item.limitation_id for item in limitations])
                violations.append(Violation(
                    code=CODE_QUESTION_LIMITATION_UNKNOWN,
                    severity=SEVERITY_BLOCKING,
                    subject_id=subject,
                    detail=(f"必问项 {subject} 回指未知局限 "
                            f"{limitation_id!r}"
                            + (f"（疑似 {hint} 的编号笔误）" if hint else ""))))
        if not question.evidence_ids:
            violations.append(Violation(
                code=CODE_QUESTION_EVIDENCE_MISSING,
                severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=f"必问项 {subject} 的答句未引用任何证据"))
        for evidence_id in question.evidence_ids:
            if normalize_token(evidence_id) not in evidence_index:
                violations.append(Violation(
                    code=CODE_QUESTION_EVIDENCE_UNKNOWN,
                    severity=SEVERITY_BLOCKING,
                    subject_id=subject,
                    detail=(f"必问项 {subject} 引用未登记证据 "
                            f"{evidence_id!r}")))
    return violations


def check_duplicates(limitations: Sequence[Limitation],
                     questions: Sequence[ReviewerQuestion],
                     config: Mapping[str, Any]) -> list[Violation]:
    """局限陈述与必问项的高度相似只登记为提醒，供作者合并。"""
    violations: list[Violation] = []
    threshold = float(config.get("duplicate_statement_jaccard", 0.90))
    for index, current in enumerate(limitations):
        for prior in limitations[:index]:
            similarity = jaccard(current.statement, prior.statement)
            if similarity >= threshold:
                violations.append(Violation(
                    code=CODE_LIMITATION_DUPLICATE,
                    severity=SEVERITY_WARNING,
                    subject_id=current.limitation_id,
                    detail=(f"局限 {current.limitation_id} 与 "
                            f"{prior.limitation_id} 的陈述相似度 "
                            f"{similarity:.3f}，疑似重复")))
    for index, current in enumerate(questions):
        for prior in questions[:index]:
            similarity = jaccard(
                f"{current.question} {current.answer}",
                f"{prior.question} {prior.answer}")
            if similarity >= threshold:
                violations.append(Violation(
                    code=CODE_QUESTION_DUPLICATE, severity=SEVERITY_WARNING,
                    subject_id=current.question_id,
                    detail=(f"必问项 {current.question_id} 与 "
                            f"{prior.question_id} 的问答相似度 "
                            f"{similarity:.3f}，疑似重复")))
    return violations


def check_category_markers(limitations: Sequence[Limitation]) \
        -> list[Violation]:
    """类别措辞 lint：正文完全不像该类别时提醒，不阻断（改写由作者完成）。"""
    violations: list[Violation] = []
    for limitation in limitations:
        if limitation.category not in CATEGORIES:
            continue
        markers = category_markers_in(limitation.combined_text(),
                                      limitation.category)
        if markers:
            continue
        if limitation.category == CATEGORY_VERSION \
                and has_version_token(limitation.combined_text()):
            continue
        violations.append(Violation(
            code=CODE_CATEGORY_MARKER_MISSING, severity=SEVERITY_WARNING,
            subject_id=limitation.limitation_id,
            detail=(f"局限 {limitation.limitation_id} 归入 "
                    f"{CATEGORY_LABELS[limitation.category]}，但正文没有"
                    "该类别措辞，需人工确认归类")))
    return violations


def check_completeness_target(coverage: CoverageSummary,
                              config: Mapping[str, Any]) -> list[Violation]:
    """总完整率低于目标时登记为提醒（指标本身已在产物中公开）。"""
    target = float(config.get("min_completeness_ratio", 1.0))
    if coverage.completeness_ratio + 1e-12 < target:
        return [Violation(
            code=CODE_COMPLETENESS_BELOW_TARGET, severity=SEVERITY_WARNING,
            subject_id="coverage",
            detail=(f"总完整率 {coverage.completeness_ratio:.3f} 低于目标 "
                    f"{target:.3f}"))]
    return []


def sort_violations(violations: Sequence[Violation]) -> list[Violation]:
    return sorted(violations,
                  key=lambda v: (VIOLATION_RANK.get(v.severity, 9),
                                 v.code, v.subject_id, v.detail))


# ---------------------------------------------------------------------------
# 6. 覆盖度计算：四类矩阵 + 总账（每个数字都由输入重算）
# ---------------------------------------------------------------------------


def compute_categories(limitations: Sequence[Limitation],
                       config: Mapping[str, Any]) -> list[CategoryCoverage]:
    """按固定四类统计条数、严重度加权和、证据引用数与是否达标。"""
    target = int(config.get("min_limitations_per_category", 1))
    categories: list[CategoryCoverage] = []
    for category in CATEGORIES:
        subset = [item for item in limitations
                  if item.category == category]
        categories.append(CategoryCoverage(
            category=category,
            limitation_count=len(subset),
            limitation_ids=[item.limitation_id for item in subset],
            weighted_severity=sum(item.weight() for item in subset),
            citation_count=sum(len(item.evidence_ids) for item in subset),
            covered=len(subset) >= target,
            target=target,
        ))
    return categories


def limitation_is_complete(limitation: Limitation,
                           evidence_index: Mapping[str, Any],
                           config: Mapping[str, Any]) -> bool:
    """一条局限是否「可交付」：类别合法、陈述/影响够长、证据全部已登记。"""
    if limitation.category not in CATEGORIES:
        return False
    if limitation.severity not in SEVERITIES:
        return False
    if text_length(limitation.statement) \
            < int(config.get("min_statement_chars", 6)):
        return False
    if text_length(limitation.impact) \
            < int(config.get("min_impact_chars", 4)):
        return False
    if len(limitation.evidence_ids) \
            < int(config.get("min_evidence_per_limitation", 1)):
        return False
    return all(normalize_token(eid) in evidence_index
               for eid in limitation.evidence_ids)


def question_is_answered(question: ReviewerQuestion,
                         limitation_index: Mapping[str, Any],
                         evidence_index: Mapping[str, Any],
                         config: Mapping[str, Any]) -> bool:
    """一个必问项是否「已自答」：答句够长、回指与证据全部已登记。"""
    if text_length(question.answer) < int(config.get("min_answer_chars", 12)):
        return False
    if not question.limitation_ids or not question.evidence_ids:
        return False
    if any(normalize_token(lid) not in limitation_index
           for lid in question.limitation_ids):
        return False
    return all(normalize_token(eid) in evidence_index
               for eid in question.evidence_ids)


def absorbed_flag_ids(flags: Sequence[FlagRecord],
                      limitations: Sequence[Limitation]) -> set[str]:
    """被至少一条局限通过 flag_ids 引用的（规范化）flag 编号集合。"""
    known = {normalize_token(flag.flag_id) for flag in flags}
    referenced: set[str] = set()
    for limitation in limitations:
        for flag_id in limitation.flag_ids:
            key = normalize_token(flag_id)
            if key in known:
                referenced.add(key)
    return referenced


def compute_coverage(limitations: Sequence[Limitation],
                     flags: Sequence[FlagRecord],
                     questions: Sequence[ReviewerQuestion],
                     evidence: Sequence[EvidenceItem],
                     categories: Sequence[CategoryCoverage],
                     config: Mapping[str, Any]) -> CoverageSummary:
    """总账：三类完整数 + 证据使用率 + 引用密度 + 总完整率。"""
    evidence_index = index_by(evidence, "evidence_id")
    limitation_index = index_by(limitations, "limitation_id")
    limitation_complete = sum(
        1 for item in limitations
        if limitation_is_complete(item, evidence_index, config))
    question_answered = sum(
        1 for item in questions
        if question_is_answered(item, limitation_index, evidence_index,
                                config))
    active_flags = [item for item in flags if item.active]
    absorbed = absorbed_flag_ids(flags, limitations)
    flag_absorbed = sum(1 for item in active_flags
                        if normalize_token(item.flag_id) in absorbed)
    covered = sum(1 for item in categories if item.covered)
    used = {normalize_token(eid) for item in limitations
            for eid in item.evidence_ids}
    used |= {normalize_token(eid) for item in questions
             for eid in item.evidence_ids}
    evidence_used = sum(1 for item in evidence
                        if normalize_token(item.evidence_id) in used)
    citation_total = sum(len(item.evidence_ids) for item in limitations)
    denominator = len(limitations) + len(questions) + len(active_flags)
    numerator = limitation_complete + question_answered + flag_absorbed
    completeness = safe_ratio(numerator, denominator)
    target = float(config.get("min_completeness_ratio", 1.0))
    return CoverageSummary(
        category_total=len(CATEGORIES),
        categories_covered=covered,
        category_ratio=safe_ratio(covered, len(CATEGORIES)),
        min_per_category=int(config.get("min_limitations_per_category", 1)),
        limitation_total=len(limitations),
        limitation_complete=limitation_complete,
        limitation_ratio=safe_ratio(limitation_complete, len(limitations)),
        question_total=len(questions),
        question_answered=question_answered,
        question_ratio=safe_ratio(question_answered, len(questions)),
        flag_total=len(flags),
        flag_active=len(active_flags),
        flag_absorbed=flag_absorbed,
        flag_ratio=safe_ratio(flag_absorbed, len(active_flags)),
        evidence_total=len(evidence),
        evidence_used=evidence_used,
        evidence_utilization=safe_ratio(evidence_used, len(evidence)),
        citation_total=citation_total,
        evidence_density=safe_ratio(citation_total, len(limitations)),
        weighted_severity=sum(item.weight() for item in limitations),
        completeness_ratio=completeness,
        target_ratio=target,
        meets_target=completeness + 1e-12 >= target,
    )


def category_coverage_by_name(categories: Sequence[CategoryCoverage],
                              category: str) -> CategoryCoverage | None:
    for item in categories:
        if item.category == category:
            return item
    return None


def limitations_of_category(limitations: Sequence[Limitation],
                            category: str) -> list[Limitation]:
    return [item for item in limitations if item.category == category]


def flags_for_limitation(flags: Sequence[FlagRecord],
                         limitation: Limitation) -> list[FlagRecord]:
    wanted = {normalize_token(fid) for fid in limitation.flag_ids}
    return [flag for flag in flags
            if normalize_token(flag.flag_id) in wanted]


def limitations_for_flag(limitations: Sequence[Limitation],
                         flag: FlagRecord) -> list[Limitation]:
    key = normalize_token(flag.flag_id)
    return [item for item in limitations
            if key in {normalize_token(fid) for fid in item.flag_ids}]


def questions_for_limitation(questions: Sequence[ReviewerQuestion],
                             limitation: Limitation) -> list[ReviewerQuestion]:
    key = normalize_token(limitation.limitation_id)
    return [item for item in questions
            if key in {normalize_token(lid) for lid in item.limitation_ids}]


def question_status(question: ReviewerQuestion,
                    limitation_index: Mapping[str, Any],
                    evidence_index: Mapping[str, Any],
                    config: Mapping[str, Any]) -> str:
    """必问项状态机：answered / short / unanswered / unbound。"""
    if text_length(question.answer) == 0:
        return "unanswered"
    if text_length(question.answer) < int(config.get("min_answer_chars", 12)):
        return "short"
    if not question.limitation_ids or any(
            normalize_token(lid) not in limitation_index
            for lid in question.limitation_ids):
        return "unbound"
    if not question.evidence_ids or any(
            normalize_token(eid) not in evidence_index
            for eid in question.evidence_ids):
        return "unbound"
    return "answered"


# ---------------------------------------------------------------------------
# 7. 哈希链、探针与完整分析
# ---------------------------------------------------------------------------


def limitation_chain_hash(prev_hash: str, limitation: Limitation) -> str:
    payload = round_floats({"prev_hash": prev_hash,
                            "limitation": limitation.to_dict()})
    return sha256_obj(payload)


def build_limitation_chain(limitations: Sequence[Limitation], genesis: str) \
        -> tuple[list[dict[str, str]], str]:
    """按局限编号排序串哈希链，返回逐条记录与链尾。"""
    records: list[dict[str, str]] = []
    prev = genesis
    for limitation in sorted(limitations,
                             key=lambda item: item.limitation_id):
        digest = limitation_chain_hash(prev, limitation)
        records.append({"limitation_id": limitation.limitation_id,
                        "prev_hash": prev, "record_hash": digest})
        prev = digest
    return records, prev


def verify_limitation_chain(limitations: Sequence[Limitation], genesis: str,
                            records: Sequence[Mapping[str, Any]] | None = None) \
        -> dict[str, Any]:
    """从局限记录重算整条链，与产物中的 prev/record 哈希逐条核对。"""
    mismatches: list[str] = []
    ordered = sorted(limitations, key=lambda item: item.limitation_id)
    stored = {str(item.get("limitation_id", "")): item
              for item in (records or [])}
    if records is not None and len(stored) != len(ordered):
        mismatches.append(
            f"链记录 {len(stored)} 条与局限 {len(ordered)} 条不一致")
    expected_prev = genesis
    for limitation in ordered:
        expected = limitation_chain_hash(expected_prev, limitation)
        record = stored.get(limitation.limitation_id)
        if record is not None:
            if str(record.get("prev_hash", "")) != expected_prev:
                mismatches.append(f"{limitation.limitation_id} 前驱哈希不连续")
            if str(record.get("record_hash", "")) != expected:
                mismatches.append(f"{limitation.limitation_id} 记录哈希不可复算")
        expected_prev = expected
    return {
        "ok": not mismatches and bool(limitations),
        "length": len(ordered),
        "genesis": genesis,
        "head": expected_prev,
        "mismatches": mismatches,
    }


def analyze_limitations(payload: Mapping[str, Any], *,
                        config: Mapping[str, Any] | None = None,
                        raise_on_blocking: bool = True,
                        with_recompute: bool = True) -> LimitationBundle:
    """纯函数：同一输入两次调用产出完全一致，不含文件 IO 与网络。

    ``with_recompute=False`` 供独立重算内部调用，避免重算再触发重算。
    """
    if not isinstance(payload, Mapping):
        raise LimitationsInputError("077_input 顶层必须是对象")
    cfg = dict(config) if config is not None else build_config(
        payload.get("thresholds", {}))
    evidence = parse_evidence(payload)
    limitations = parse_limitations(payload)
    flags = parse_flags(payload)
    questions = parse_questions(payload)
    evidence_index = index_by(evidence, "evidence_id")

    categories = compute_categories(limitations, cfg)
    coverage = compute_coverage(limitations, flags, questions, evidence,
                                categories, cfg)

    violations: list[Violation] = []
    violations.extend(check_categories(limitations, cfg))
    violations.extend(check_limitation_fields(limitations, evidence_index, cfg))
    violations.extend(check_evidence_usage(evidence, limitations, questions))
    violations.extend(check_flags(flags, limitations, evidence_index))
    violations.extend(check_reviewer_questions(questions, limitations,
                                               evidence_index, cfg))
    violations.extend(check_duplicates(limitations, questions, cfg))
    violations.extend(check_category_markers(limitations))
    violations.extend(check_completeness_target(coverage, cfg))
    violations = sort_violations(violations)

    blocking = [item for item in violations
                if item.severity == SEVERITY_BLOCKING]
    if blocking and raise_on_blocking:
        codes = sorted({item.code for item in blocking})
        raise LimitationStructureError(
            "局限结构存在阻断级缺陷：" + ", ".join(codes)
            + f"（共 {len(blocking)} 条）", blocking)

    genesis_payload = round_floats({
        "step": STEP_NUM,
        "evidence": [item.to_dict() for item in evidence],
        "limitations": [item.to_dict() for item in limitations],
        "flags": [item.to_dict() for item in flags],
        "questions": [item.to_dict() for item in questions],
        "config": cfg,
    })
    genesis = sha256_obj(genesis_payload)
    chain_records, chain_head = build_limitation_chain(limitations, genesis)

    bundle = LimitationBundle(
        config=cfg,
        evidence=evidence,
        limitations=limitations,
        flags=flags,
        questions=questions,
        categories=categories,
        coverage=coverage,
        violations=violations,
        chain_check={
            "ok": True,
            "length": len(chain_records),
            "genesis": genesis,
            "head": chain_head,
            "records": chain_records,
        },
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )
    bundle.recompute_check = (recompute_bundle(payload, cfg, bundle)
                              if with_recompute
                              else {"ok": True, "skipped": True,
                                    "checked_limitations": len(limitations),
                                    "checked_questions": len(questions),
                                    "mismatches": []})
    return bundle


def recompute_bundle(payload: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: LimitationBundle) -> dict[str, Any]:
    """独立第二遍：重跑完整分析，逐项比对条数、类别、覆盖与链头。"""
    fresh = analyze_limitations(payload, config=config,
                                raise_on_blocking=False,
                                with_recompute=False)
    mismatches: list[str] = []
    if len(fresh.limitations) != len(reference.limitations):
        mismatches.append("局限条数不一致")
    if len(fresh.questions) != len(reference.questions):
        mismatches.append("必问项条数不一致")
    if len(fresh.flags) != len(reference.flags):
        mismatches.append("flag 条数不一致")
    left = [(item.category, list(item.limitation_ids))
            for item in reference.categories]
    right = [(item.category, list(item.limitation_ids))
             for item in fresh.categories]
    if [pair[0] for pair in left] != [pair[0] for pair in right]:
        mismatches.append("四类矩阵顺序与重算不一致")
    elif [pair[1] for pair in left] != [pair[1] for pair in right]:
        mismatches.append("类别内局限编号与重算不一致")
    if round_floats(reference.coverage.to_dict()) \
            != round_floats(fresh.coverage.to_dict()):
        mismatches.append("覆盖度与重算不一致")
    if reference.chain_check.get("head") != fresh.chain_check.get("head"):
        mismatches.append("局限链链头与重算不一致")
    if [item.to_dict() for item in reference.violations] \
            != [item.to_dict() for item in fresh.violations]:
        mismatches.append("违规清单与重算不一致")
    return {
        "ok": not mismatches,
        "checked_limitations": len(fresh.limitations),
        "checked_questions": len(fresh.questions),
        "mismatches": mismatches,
        "recomputed_head": fresh.chain_check.get("head", ""),
    }


def run_detector_probes(payload: Mapping[str, Any],
                        config: Mapping[str, Any]) -> dict[str, Any]:
    """四个故意破坏的副本，证明四类阻断检测器确实会触发。"""
    probes: list[dict[str, Any]] = []

    def add(name: str, expected_code: str,
            mutate: Callable[[dict[str, Any]], None]) -> None:
        candidate = copy.deepcopy(dict(payload))
        try:
            mutate(candidate)
        except (KeyError, IndexError, TypeError) as exc:
            probes.append({"probe": name, "expected_code": expected_code,
                           "fired": False, "codes": [],
                           "error": f"{type(exc).__name__}: {exc}"})
            return
        probe_bundle = analyze_limitations(candidate, config=config,
                                           raise_on_blocking=False)
        codes = sorted({item.code for item in probe_bundle.blocking()})
        probes.append({
            "probe": name,
            "expected_code": expected_code,
            "fired": expected_code in codes,
            "codes": codes,
            "blocking_count": len(probe_bundle.blocking()),
        })

    def drop_category(candidate: dict[str, Any]) -> None:
        target = candidate["limitations"][0]["category"]
        candidate["limitations"] = [
            row for row in candidate["limitations"]
            if row.get("category") != target]

    def clear_evidence(candidate: dict[str, Any]) -> None:
        candidate["limitations"][0]["evidence_ids"] = []

    def blank_answer(candidate: dict[str, Any]) -> None:
        candidate["reviewer_questions"][0]["answer"] = ""

    def drop_flag_link(candidate: dict[str, Any]) -> None:
        active = [row for row in candidate["flags"]
                  if _as_bool(row.get("active"), default=True)]
        if not active:
            raise KeyError("没有激活 flag 可供破坏")
        target = active[0]["flag_id"]
        for row in candidate["limitations"]:
            row["flag_ids"] = [fid for fid in row.get("flag_ids", [])
                               if fid != target]

    add("missing_category", CODE_CATEGORY_MISSING, drop_category)
    add("missing_evidence", CODE_EVIDENCE_MISSING, clear_evidence)
    add("unanswered_question", CODE_QUESTION_UNANSWERED, blank_answer)
    add("unabsorbed_flag", CODE_FLAG_UNABSORBED, drop_flag_link)
    return {
        "probe_count": len(probes),
        "fired_count": sum(1 for item in probes if item["fired"]),
        "all_fired": all(item["fired"] for item in probes),
        "probes": probes,
    }


def summarize_violation_codes(bundle: LimitationBundle) -> dict[str, int]:
    counts: dict[str, int] = {}
    for violation in bundle.violations:
        counts[violation.code] = counts.get(violation.code, 0) + 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------------------
# 8. 输入装载、可选上游与产物渲染
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 077_input.json；缺输入直接抛 EvidenceError 阻塞，不兜底造假。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise LimitationsInputError("077_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise LimitationsInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise LimitationsInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return dict(payload), config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """读取上游产物的形态信息（标题/键数/字节数），不复制其结论。"""
    path = _Path(view.path)
    summary: dict[str, Any] = {"kind": "file", "files": 1, "shape": ""}
    if path.is_dir():
        files = sorted(p for p in path.glob("*") if p.is_file())
        summary["kind"] = "directory"
        summary["files"] = len(files)
        summary["shape"] = ",".join(p.name for p in files[:5])
        return summary
    suffix = path.suffix.lower()
    try:
        text = path.read_text(encoding=io.ENCODING)
    except (OSError, UnicodeDecodeError):
        summary["shape"] = "unreadable"
        return summary
    if suffix == ".json":
        try:
            data = json.loads(text)
            if isinstance(data, Mapping):
                summary["shape"] = f"json_object/{len(data)}_keys"
            elif isinstance(data, list):
                summary["shape"] = f"json_array/{len(data)}_items"
            else:
                summary["shape"] = "json_scalar"
        except json.JSONDecodeError:
            summary["shape"] = "json_invalid"
    elif suffix in (".md", ".txt"):
        first = next((line.strip() for line in text.splitlines()
                      if line.strip()), "")
        summary["shape"] = first[:80]
    elif suffix == ".csv":
        summary["shape"] = f"csv_lines/{len(text.splitlines())}"
    elif suffix == ".jsonl":
        summary["shape"] = f"jsonl_lines/{len(text.splitlines())}"
    return summary


def collect_upstream_refs(ctx: Any, payload: Mapping[str, Any]) \
        -> dict[str, Any]:
    """对可选上游 072/074/075 逐条登记可用性；缺失如实记因，不算失败。"""
    raw_targets = payload.get("upstream_cross_references",
                              list(DEFAULT_UPSTREAM_TARGETS))
    if not isinstance(raw_targets, list):
        raw_targets = list(DEFAULT_UPSTREAM_TARGETS)
    records: list[dict[str, Any]] = []
    for value in raw_targets:
        try:
            num = int(value)
        except (TypeError, ValueError):
            records.append({"step": str(value), "available": False,
                            "referenced": False,
                            "reason": "target_not_integer", "shape": "",
                            "sha256": ""})
            continue
        if num >= STEP_NUM or num < 1:
            records.append({"step": num, "available": False,
                            "referenced": False,
                            "reason": "future_or_self_step_cannot_be_upstream",
                            "shape": "", "sha256": ""})
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({"step": num, "available": False,
                            "referenced": False,
                            "reason": "upstream_artifact_missing",
                            "shape": "", "sha256": ""})
            continue
        origin = next((item for item in ctx.data_origins
                       if item.get("name") == f"upstream_{num:03d}"), None)
        info = summarize_upstream(view)
        records.append({
            "step": num, "available": True, "referenced": True,
            "reason": "upstream_artifact_present",
            "kind": info["kind"], "files": info["files"],
            "shape": info["shape"],
            "sha256": str(origin.get("sha256", "")) if origin else "",
        })
    available = sum(1 for item in records if item["available"])
    return {
        "targets": [item["step"] for item in records],
        "records": records,
        "available": available,
        "unavailable": len(records) - available,
        "note": ("上游缺失不作失败；未来步骤不可作为上游；"
                 "只登记产物形态与哈希，不复制上游结论"),
    }


def fmt_number(value: float | None, *, digits: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not math.isfinite(value):
        return "—"
    return f"{value:.{digits}g}"


def evidence_label(evidence: Sequence[EvidenceItem], evidence_id: str) -> str:
    """把证据编号渲染成「编号（定位符）」；未登记时显式标注。"""
    target = normalize_token(evidence_id)
    for item in evidence:
        if normalize_token(item.evidence_id) == target:
            locator = item.locator or "未给定位符"
            return f"{item.evidence_id}（{locator}）"
    return f"{evidence_id}（未登记）"


def evidence_by_id(evidence: Sequence[EvidenceItem],
                   evidence_id: str) -> EvidenceItem | None:
    target = normalize_token(evidence_id)
    for item in evidence:
        if normalize_token(item.evidence_id) == target:
            return item
    return None


def render_overview_section(bundle: LimitationBundle) -> list[str]:
    """第一节：覆盖总账 + 判定口径（全部数字来自产物记录）。"""
    coverage = bundle.coverage
    lines = [
        io.markdown_table(
            ["统计项", "取值"],
            [["局限条数", coverage.limitation_total],
             ["四类覆盖", f"{coverage.categories_covered}/"
              f"{coverage.category_total}"],
             ["每类下限", coverage.min_per_category],
             ["局限完整数", coverage.limitation_complete],
             ["必问项条数", coverage.question_total],
             ["必问项已自答", coverage.question_answered],
             ["flag 条数", coverage.flag_total],
             ["激活 flag", coverage.flag_active],
             ["已吸收激活 flag", coverage.flag_absorbed],
             ["证据登记数", coverage.evidence_total],
             ["证据被引用数", coverage.evidence_used],
             ["证据使用率", f"{coverage.evidence_utilization:.3f}"],
             ["证据引用总数", coverage.citation_total],
             ["引用密度（条/局限）", f"{coverage.evidence_density:.3f}"],
             ["严重度加权和", coverage.weighted_severity],
             ["总完整率", f"{coverage.completeness_ratio:.3f}"],
             ["总完整率目标", f"{coverage.target_ratio:.3f}"],
             ["阻断级缺陷", len(bundle.blocking())],
             ["提醒级缺陷", len(bundle.warnings())]]),
        "",
        "判定口径（程序只做覆盖计算与绑定校验，不代写局限内容）：",
        "",
        "- 样本、范围、主观性、版本依赖是固定四类；任何一类低于每类下限，"
        "整步判定为不合格。",
        "- 每条局限必须引用至少一条已登记证据；引用未登记编号即阻断。",
        "- 每个审稿人必问项必须有达到长度下限的答句，并回指已登记局限、"
        "引用已登记证据。",
        "- 激活状态的 flag 必须被至少一条局限通过 flag_ids 吸收；"
        "未激活 flag 只登记，不计入覆盖分母。",
        "- 总完整率 =（完整局限数 + 已自答必问项数 + 已吸收激活 flag 数）"
        "/（局限数 + 必问项数 + 激活 flag 数）。",
        "",
    ]
    return lines


def render_category_section(bundle: LimitationBundle, category: str,
                            section_no: int) -> list[str]:
    """四类各自的正文小节：陈述、影响、缓解、残余风险与证据绑定。"""
    label = CATEGORY_LABELS[category]
    subset = limitations_of_category(bundle.limitations, category)
    matrix = category_coverage_by_name(bundle.categories, category)
    lines = [
        (f"本类登记 {len(subset)} 条局限，严重度加权和 "
         f"{matrix.weighted_severity if matrix else 0}，"
         f"证据引用 {matrix.citation_count if matrix else 0} 条；"
         f"覆盖状态：{'达标' if matrix and matrix.covered else '未达标'}。"),
        "",
    ]
    if not subset:
        lines.extend([
            f"本类别没有登记任何{label}条目；覆盖矩阵已把该类别记为缺口。",
            "",
        ])
        return lines
    for index, limitation in enumerate(subset, 1):
        flags = flags_for_limitation(bundle.flags, limitation)
        answers = questions_for_limitation(bundle.questions, limitation)
        evidence_text = "、".join(
            evidence_label(bundle.evidence, eid)
            for eid in limitation.evidence_ids) or "（未引用证据）"
        lines.append(
            f"### {section_no}.{index} {limitation.limitation_id} · "
            f"{SEVERITY_LABELS.get(limitation.severity, '未分级')}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["类别", f"{limitation.category}（{label}）"],
             ["严重度", f"{limitation.severity}"
              f"（权重 {limitation.weight()}）"],
             ["来源步骤", limitation.source_step
              if limitation.source_step is not None else "—"],
             ["关联 flag", "、".join(flag.flag_id for flag in flags) or "—"],
             ["引用证据", evidence_text],
             ["缓解措施", limitation.mitigation or "—"],
             ["残余风险", limitation.residual_risk or "—"],
             ["对应必问项", "、".join(item.question_id for item in answers)
              or "—"]]))
        lines.append("")
        lines.append(f"陈述：{display_text(limitation.statement)}")
        lines.append("")
        lines.append(f"影响：{display_text(limitation.impact)}")
        lines.append("")
        if limitation.note:
            lines.append(f"记录备注：{limitation.note}")
            lines.append("")
    return lines


def render_binding_section(bundle: LimitationBundle) -> list[str]:
    """证据绑定表：一行一对（局限, 证据），可直接与 CSV 对照。"""
    rows = render_binding_rows(bundle)
    lines = [
        (f"本节给出 {len(rows)} 条绑定关系，覆盖 "
         f"{len({row['limitation_id'] for row in rows})} 条局限与 "
         f"{len({row['evidence_id'] for row in rows})} 条证据。"),
        "",
    ]
    if not rows:
        lines.extend(["没有任何证据绑定关系；该情况已被覆盖矩阵登记。", ""])
        return lines
    lines.append(io.markdown_table(
        ["局限", "类别", "严重度", "证据", "来源步骤", "定位符", "证据类型"],
        [[row["limitation_id"], row["category"], row["severity"],
          row["evidence_id"], row["evidence_source_step"],
          row["evidence_locator"], row["evidence_kind"]]
         for row in rows]))
    lines.append("")
    return lines


def render_qa_section(bundle: LimitationBundle) -> list[str]:
    """审稿人必问项逐条自答：问题、答句、回指局限、引用证据与状态。"""
    limitation_index = index_by(bundle.limitations, "limitation_id")
    evidence_index = index_by(bundle.evidence, "evidence_id")
    lines = [
        (f"本节逐条先答 {len(bundle.questions)} 个审稿人必问项；"
         "状态由答句长度、局限回指与证据引用三项校验共同决定。"),
        "",
    ]
    if not bundle.questions:
        lines.extend(["没有任何必问项记录，已在覆盖矩阵登记为缺口。", ""])
        return lines
    for index, question in enumerate(bundle.questions, 1):
        status = question_status(question, limitation_index, evidence_index,
                                 bundle.config)
        lines.append(f"### 7.{index} {question.question_id} · "
                     f"优先级 {SEVERITY_LABELS.get(question.priority, '—')}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["问题", display_text(question.question)],
             ["自答", display_text(question.answer) or "（缺答句）"],
             ["答句字数", text_length(question.answer)],
             ["回指局限", "、".join(question.limitation_ids) or "（缺回指）"],
             ["引用证据", "、".join(
                 evidence_label(bundle.evidence, eid)
                 for eid in question.evidence_ids) or "（缺证据）"],
             ["状态", status]]))
        lines.append("")
    return lines


def render_flag_section(bundle: LimitationBundle) -> list[str]:
    """flag 归并情况：激活、吸收与所归属的局限条目。"""
    lines = [
        (f"本节登记 {bundle.coverage.flag_total} 条研究 flag，其中激活 "
         f"{bundle.coverage.flag_active} 条、已吸收 "
         f"{bundle.coverage.flag_absorbed} 条；未激活 flag 不计入覆盖分母。"),
        "",
    ]
    if not bundle.flags:
        lines.extend(["没有任何 flag 记录。", ""])
        return lines
    rows: list[list[Any]] = []
    for flag in bundle.flags:
        holders = limitations_for_flag(bundle.limitations, flag)
        rows.append([
            flag.flag_id,
            flag.source_step if flag.source_step is not None else "—",
            CATEGORY_SHORT.get(flag.category, flag.category or "—"),
            SEVERITY_LABELS.get(flag.severity, flag.severity or "—"),
            "是" if flag.active else "否",
            "、".join(item.limitation_id for item in holders) or "—",
            "是" if holders else "否",
            "、".join(flag.evidence_ids) or "—",
            display_text(flag.statement)[:60],
        ])
    lines.append(io.markdown_table(
        ["flag", "来源步骤", "类别", "严重度", "激活", "吸收局限",
         "已吸收", "证据", "陈述"],
        rows))
    lines.append("")
    return lines


def render_governance_section(bundle: LimitationBundle,
                              upstream: Mapping[str, Any],
                              ctx: Any) -> list[str]:
    """最后一节：覆盖度复算、哈希链、独立重算、上游与数据血缘。"""
    chain = bundle.chain_check
    recompute = bundle.recompute_check
    coverage = bundle.coverage
    lines = [
        io.markdown_table(
            ["复核项", "结果"],
            [["局限链长度", chain.get("length", 0)],
             ["局限链链头", chain.get("head", "")],
             ["局限链校验", "一致" if chain.get("ok") else "不一致"],
             ["独立重算局限数", recompute.get("checked_limitations", 0)],
             ["独立重算必问项数", recompute.get("checked_questions", 0)],
             ["独立重算一致性", "一致" if recompute.get("ok") else "不一致"],
             ["重算差异项",
              "、".join(recompute.get("mismatches", [])) or "无"],
             ["四类覆盖", f"{coverage.categories_covered}/"
              f"{coverage.category_total}"],
             ["总完整率", f"{coverage.completeness_ratio:.3f}"],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
        "上游产物登记（072/074/075 全部按可选读取；缺失不影响本步执行）：",
        "",
    ]
    rows = []
    for record in upstream.get("records", []):
        rows.append([
            record["step"],
            "是" if record.get("available") else "否",
            "是" if record.get("referenced") else "否",
            record.get("reason", ""),
            str(record.get("shape", ""))[:60] or "—",
            (str(record.get("sha256", ""))[:16] + "…")
            if record.get("sha256") else "—",
        ])
    lines.append(io.markdown_table(
        ["步骤", "可用", "纳入血缘", "原因", "形态", "SHA-256(前16位)"],
        rows or [["—", "—", "—", "无目标", "—", "—"]]))
    lines.append("")
    origin_rows = [[item["name"], item["origin"], item["path"],
                    item["sha256"][:16] + "…" if item.get("sha256") else "—"]
                   for item in getattr(ctx, "data_origins", [])]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows or [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        "- 本稿只做覆盖计算、证据绑定校验与文本组织，不替研究者撰写"
        "局限陈述或缓解措施。",
        "- 四类齐全且证据绑定成立，只说明结构合规，不代表局限分析充分；"
        "充分性仍需作者与审稿人判断。",
        "- 激活 flag 未吸收会阻断本步，避免局限章节漏掉研究过程中已登记的提醒。",
        "- 自检模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据。",
        "",
    ])
    return lines


def render_document_md(bundle: LimitationBundle,
                       upstream: Mapping[str, Any],
                       ctx: Any) -> str:
    """主产物：局限性章节稿，九个固定章节全部由数据渲染。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 局限性章节稿",
        "",
        "> 本稿由程序依据结构化局限条目、研究 flag、证据登记与审稿人必问项"
        "渲染；所有陈述性内容均来自输入，程序只做分类、计数、绑定校验与"
        "覆盖度计算。",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["主产物", spec.artifact_rel],
             ["验收标准", "至少覆盖四类；每条局限对应证据；"
              "审稿人必问项先自答"],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
    ]
    sections: list[tuple[str, list[str]]] = [
        (DOC_SECTIONS[0], render_overview_section(bundle)),
        (DOC_SECTIONS[1], render_category_section(bundle, CATEGORY_SAMPLE, 2)),
        (DOC_SECTIONS[2], render_category_section(bundle, CATEGORY_SCOPE, 3)),
        (DOC_SECTIONS[3], render_category_section(
            bundle, CATEGORY_SUBJECTIVITY, 4)),
        (DOC_SECTIONS[4], render_category_section(bundle, CATEGORY_VERSION, 5)),
        (DOC_SECTIONS[5], render_binding_section(bundle)),
        (DOC_SECTIONS[6], render_qa_section(bundle)),
        (DOC_SECTIONS[7], render_flag_section(bundle)),
        (DOC_SECTIONS[8], render_governance_section(bundle, upstream, ctx)),
    ]
    for index, (title, body) in enumerate(sections, 1):
        lines.append(f"## {index}. {title}")
        lines.append("")
        lines.extend(body)
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# 9. 结构化产物渲染
# ---------------------------------------------------------------------------


def render_matrix_payload(bundle: LimitationBundle,
                          upstream: Mapping[str, Any],
                          ctx: Any) -> dict[str, Any]:
    """覆盖矩阵 JSON：四类矩阵 + 总账 + 原始记录 + 违规 + 核验。"""
    spec = spec_of(STEP_NUM)
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec.duty,
        "spec_acceptance": spec.acceptance,
        "artifact": spec.artifact_rel,
        "generated_at": io.utc_now_iso(),
        "data_origin": "SYNTHETIC_SELFTEST" if bundle.synthetic
                       else "RESEARCHER_INPUT",
        "notice": bundle.notice,
        "synthetic": bool(bundle.synthetic),
        "config": dict(bundle.config),
        "categories": [item.to_dict() for item in bundle.categories],
        "category_order": list(CATEGORIES),
        "coverage": bundle.coverage.to_dict(),
        "evidence": [item.to_dict() for item in bundle.evidence],
        "limitations": [item.to_dict() for item in bundle.limitations],
        "flags": [item.to_dict() for item in bundle.flags],
        "questions": [item.to_dict() for item in bundle.questions],
        "violations": [item.to_dict() for item in bundle.violations],
        "violation_summary": summarize_violation_codes(bundle),
        "blocking_codes": sorted({item.code for item in bundle.blocking()}),
        "chain_check": {key: value
                        for key, value in bundle.chain_check.items()
                        if key != "records"},
        "chain_records": bundle.chain_check.get("records", []),
        "recompute_check": dict(bundle.recompute_check),
        "upstream_cross_references": dict(upstream),
        "data_origins": list(getattr(ctx, "data_origins", [])),
        "section_titles": list(DOC_SECTIONS),
        "required_category_sections": list(REQUIRED_CATEGORY_SECTIONS),
    }


def render_binding_rows(bundle: LimitationBundle) -> list[dict[str, Any]]:
    """证据绑定明细：一行一对（局限, 证据），字段与 CSV 表头一致。"""
    rows: list[dict[str, Any]] = []
    for limitation in bundle.limitations:
        for evidence_id in limitation.evidence_ids:
            item = evidence_by_id(bundle.evidence, evidence_id)
            rows.append({
                "limitation_id": limitation.limitation_id,
                "category": limitation.category,
                "severity": limitation.severity,
                "evidence_id": evidence_id,
                "evidence_source_step": item.source_step
                if item and item.source_step is not None else "",
                "evidence_locator": item.locator if item else "",
                "evidence_kind": item.kind if item else "",
                "evidence_description": item.description if item else "",
            })
    return rows


def render_qa_records(bundle: LimitationBundle) -> list[dict[str, Any]]:
    """必问项自答审计 JSONL：逐条状态 + 答句哈希 + 记录链。"""
    limitation_index = index_by(bundle.limitations, "limitation_id")
    evidence_index = index_by(bundle.evidence, "evidence_id")
    prev = str(bundle.chain_check.get("genesis", ""))
    records: list[dict[str, Any]] = []
    for question in bundle.questions:
        payload = {
            "question_id": question.question_id,
            "priority": question.priority,
            "question": normalize_text(question.question),
            "answer_chars": text_length(question.answer),
            "limitation_ids": "|".join(question.limitation_ids),
            "evidence_ids": "|".join(question.evidence_ids),
            "status": question_status(question, limitation_index,
                                      evidence_index, bundle.config),
            "answer_sha256": sha256_text(normalize_text(question.answer)),
        }
        digest = sha256_obj({"prev_hash": prev, "record": payload})
        record = {key: payload[key] for key in QA_FIELDS if key in payload}
        record["prev_hash"] = prev
        record["record_hash"] = digest
        records.append(record)
        prev = digest
    return records


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for case in cases if case["passed"]),
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(bundle: LimitationBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                probes: Mapping[str, Any],
                                violation_summary: Mapping[str, int]) \
        -> dict[str, Any]:
    blocking = bundle.blocking()
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "blocking_count": len(blocking),
        "warning_count": len(bundle.warnings()),
        "blocking_codes": sorted({item.code for item in blocking}),
        "violation_summary": dict(violation_summary),
        "coverage": bundle.coverage.to_dict(),
        "categories": [item.to_dict() for item in bundle.categories],
        "chain_check": {key: value
                        for key, value in bundle.chain_check.items()
                        if key != "records"},
        "recompute_check": dict(bundle.recompute_check),
        "detector_probes": dict(probes),
        "upstream_cross_references": dict(upstream),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for case in cases if case["passed"]),
        },
        "statement": ("四类缺类、局限缺证据、必问项缺自答、激活 flag 未吸收，"
                      "任一出现即阻断；全部核验项基于真实计算与产物内容"),
    }


def verify_qa_chain(records: Sequence[Mapping[str, Any]], genesis: str) \
        -> dict[str, Any]:
    """按产物记录重算必问项自答链：逐条核对前驱哈希与记录哈希。"""
    mismatches: list[str] = []
    prev = genesis
    fields = ("question_id", "priority", "question", "answer_chars",
              "limitation_ids", "evidence_ids", "status", "answer_sha256")
    for index, record in enumerate(records, 1):
        payload = {key: record.get(key, "") for key in fields}
        if str(record.get("prev_hash", "")) != prev:
            mismatches.append(f"第 {index} 条前驱哈希不连续")
        expected = sha256_obj({"prev_hash": prev, "record": payload})
        if str(record.get("record_hash", "")) != expected:
            mismatches.append(f"第 {index} 条记录哈希不可复算")
        prev = str(record.get("record_hash", ""))
    return {
        "ok": not mismatches and bool(records),
        "length": len(records),
        "genesis": genesis,
        "head": prev,
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# 10. 自测辅助：确定性用例记录与异常断言
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测记录；数值比较可给容差，其余按相等判定。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    """断言调用抛出指定异常；抛其他异常或未抛出都算失败。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _expect_codes(payload: Mapping[str, Any],
                  config: Mapping[str, Any],
                  expected: Sequence[str]) -> bool:
    """对一份输入运行非阻断分析，核对阻断代码集合是否包含期望项。"""
    try:
        bundle = analyze_limitations(payload, config=config,
                                     raise_on_blocking=False)
    except LimitationsInputError:
        return False
    codes = {item.code for item in bundle.blocking()}
    return all(code in codes for code in expected)


def _self_test_material() -> dict[str, Any]:
    """自测专用合成材料：结构真实、标识与文本均为合成，不写入科研产物。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "thresholds": {
            "min_limitations_per_category": 1,
            "min_evidence_per_limitation": 1,
            "min_answer_chars": 12,
            "min_statement_chars": 6,
            "min_impact_chars": 4,
            "duplicate_statement_jaccard": 0.9,
            "min_completeness_ratio": 1.0,
        },
        "evidence": [
            {"evidence_id": "SE1", "source_step": 72,
             "locator": "table:syn-72-01/row:02", "kind": "robustness",
             "description": "合成稳健性记录一"},
            {"evidence_id": "SE2", "source_step": 72,
             "locator": "table:syn-72-01/row:05", "kind": "robustness",
             "description": "合成稳健性记录二"},
            {"evidence_id": "SE3", "source_step": 74,
             "locator": "table:syn-74-02/row:01", "kind": "sensitivity",
             "description": "合成敏感性记录一"},
            {"evidence_id": "SE4", "source_step": 74,
             "locator": "section:syn-74-03", "kind": "sensitivity",
             "description": "合成敏感性记录二"},
            {"evidence_id": "SE5", "source_step": 75,
             "locator": "table:syn-75-01/row:03", "kind": "annotation",
             "description": "合成标注记录一"},
            {"evidence_id": "SE6", "source_step": 75,
             "locator": "table:syn-75-02/row:02", "kind": "annotation",
             "description": "合成标注记录二"},
            {"evidence_id": "SE7", "source_step": 71,
             "locator": "section:syn-71-env", "kind": "environment",
             "description": "合成环境记录一"},
            {"evidence_id": "SE8", "source_step": 71,
             "locator": "section:syn-71-lock", "kind": "environment",
             "description": "合成环境记录二"},
            {"evidence_id": "SE9", "source_step": 73,
             "locator": "table:syn-73-04/row:07", "kind": "descriptive",
             "description": "合成描述记录，故意不被引用"},
        ],
        "flags": [
            {"flag_id": "SFL1", "source_step": 74, "category": "sample",
             "severity": "high", "statement": "合成 flag 一",
             "evidence_ids": ["SE3"], "active": True},
            {"flag_id": "SFL2", "source_step": 72, "category": "sample",
             "severity": "medium", "statement": "合成 flag 二",
             "evidence_ids": ["SE1"], "active": True},
            {"flag_id": "SFL3", "source_step": 74, "category": "scope",
             "severity": "high", "statement": "合成 flag 三",
             "evidence_ids": ["SE4"], "active": True},
            {"flag_id": "SFL4", "source_step": 75,
             "category": "subjectivity", "severity": "medium",
             "statement": "合成 flag 四", "evidence_ids": ["SE5"],
             "active": True},
            {"flag_id": "SFL5", "source_step": 71,
             "category": "version_dependency", "severity": "high",
             "statement": "合成 flag 五", "evidence_ids": ["SE7"],
             "active": True},
            {"flag_id": "SFL6", "source_step": 71,
             "category": "version_dependency", "severity": "low",
             "statement": "合成 flag 六（已关闭）", "evidence_ids": ["SE8"],
             "active": False},
        ],
        "limitations": [
            {"limitation_id": "SL1", "category": "sample",
             "statement": "合成样本局限一：合成样本的纳入范围受合成筛选口径限制。",
             "impact": "合成样本层面的差异会限制合成结果的适用范围。",
             "evidence_ids": ["SE1", "SE3"],
             "mitigation": "在合成敏感性分析中重复合成筛选口径。",
             "residual_risk": "合成残余风险一。",
             "severity": "high", "source_step": 74, "flag_ids": ["SFL1"]},
            {"limitation_id": "SL2", "category": "sample",
             "statement": "合成样本局限二：合成子集在留一法下出现方向变化。",
             "impact": "合成样本的稳定性使合成区间难以收窄。",
             "evidence_ids": ["SE2"],
             "mitigation": "并列给出留一法的合成结果。",
             "residual_risk": "合成残余风险二。",
             "severity": "medium", "source_step": 72, "flag_ids": ["SFL2"]},
            {"limitation_id": "SL3", "category": "scope",
             "statement": "合成范围局限一：合成结论只在合成条件层级内成立。",
             "impact": "合成范围的外推边界受合成条件约束。",
             "evidence_ids": ["SE4"],
             "mitigation": "显式写出合成条件的适用边界。",
             "residual_risk": "合成残余风险三。",
             "severity": "high", "source_step": 74, "flag_ids": ["SFL3"]},
            {"limitation_id": "SL4", "category": "scope",
             "statement": "合成范围局限二：合成指标只覆盖一种合成测量口径。",
             "impact": "合成范围的收窄使其他合成测量方式未覆盖。",
             "evidence_ids": ["SE4"],
             "mitigation": "在合成附录列出测量口径清单。",
             "residual_risk": "合成残余风险四。",
             "severity": "medium", "source_step": 74, "flag_ids": ["SFL3"]},
            {"limitation_id": "SL5", "category": "subjectivity",
             "statement": "合成主观性局限一：合成编码判定依赖合成编码者的判断。",
             "impact": "合成编码者的判断影响合成分类的稳定性。",
             "evidence_ids": ["SE5"],
             "mitigation": "保留合成分歧条目清单并逐条复核。",
             "residual_risk": "合成残余风险五。",
             "severity": "medium", "source_step": 75, "flag_ids": ["SFL4"]},
            {"limitation_id": "SL6", "category": "subjectivity",
             "statement": "合成主观性局限二：合成编码手册的解释空间影响一致性。",
             "impact": "合成解释口径差异使边界条目不稳定。",
             "evidence_ids": ["SE6"],
             "mitigation": "补充边界条目的合成判定规则。",
             "residual_risk": "合成残余风险六。",
             "severity": "low", "source_step": 75, "flag_ids": ["SFL4"]},
            {"limitation_id": "SL7", "category": "version_dependency",
             "statement": "合成版本依赖局限一：合成流程依赖合成工具链的特定版本。",
             "impact": "合成版本差异使结果难以逐字节复现。",
             "evidence_ids": ["SE7"],
             "mitigation": "记录合成依赖版本与运行参数快照。",
             "residual_risk": "合成残余风险七。",
             "severity": "high", "source_step": 71, "flag_ids": ["SFL5"]},
            {"limitation_id": "SL8", "category": "version_dependency",
             "statement": "合成版本依赖局限二：合成锁定清单只覆盖主依赖。",
             "impact": "合成间接依赖的版本漂移影响可复现性。",
             "evidence_ids": ["SE8"],
             "mitigation": "在合成锁定清单中补登间接依赖。",
             "residual_risk": "合成残余风险八。",
             "severity": "medium", "source_step": 71, "flag_ids": ["SFL5"]},
        ],
        "reviewer_questions": [
            {"question_id": "SQ1", "question": "合成必问项一：合成样本能否代表总体？",
             "answer": "合成样本的纳入范围受合成筛选口径限制，只能在合成子集内解释。",
             "limitation_ids": ["SL1", "SL2"], "evidence_ids": ["SE1", "SE3"],
             "priority": "high"},
            {"question_id": "SQ2", "question": "合成必问项二：合成结论能否外推？",
             "answer": "合成结论只在合成条件层级内成立，跨层外推需要额外合成验证。",
             "limitation_ids": ["SL3"], "evidence_ids": ["SE4"],
             "priority": "high"},
            {"question_id": "SQ3", "question": "合成必问项三：合成编码是否主观？",
             "answer": "合成编码判定带有合成编码者的判断成分，分歧条目已登记。",
             "limitation_ids": ["SL5"], "evidence_ids": ["SE5"],
             "priority": "high"},
            {"question_id": "SQ4", "question": "合成必问项四：换版本是否改变结果？",
             "answer": "合成流程依赖特定合成版本，换版本后需要重新跑合成回归。",
             "limitation_ids": ["SL7", "SL8"], "evidence_ids": ["SE7", "SE8"],
             "priority": "medium"},
            {"question_id": "SQ5", "question": "合成必问项五：是否还有未测构念？",
             "answer": "合成指标只覆盖一种合成测量口径，其他构念未被测量。",
             "limitation_ids": ["SL4"], "evidence_ids": ["SE4"],
             "priority": "medium"},
            {"question_id": "SQ6", "question": "合成必问项六：局限是否有缓解？",
             "answer": "每条合成局限都登记了合成缓解措施与合成残余风险。",
             "limitation_ids": ["SL1", "SL3", "SL5", "SL7"],
             "evidence_ids": ["SE1", "SE4", "SE5", "SE7"], "priority": "low"},
        ],
    }


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、文本/计数内核、数据模型、四类阻断分支与正常闭环。

    所有材料都在本函数体内内联构造；覆盖度、严重度加权、引用密度与
    哈希链均用已知参考值验证；缺类 / 缺证据 / 缺自答 / 正常四分支
    均真实运行覆盖。
    """
    cases: list[dict[str, Any]] = []

    payload = _self_test_material()
    cfg = build_config(payload["thresholds"])
    bundle = analyze_limitations(payload, config=cfg)
    evidence = [EvidenceItem.from_dict(row) for row in payload["evidence"]]
    limitations = [Limitation.from_dict(row)
                   for row in payload["limitations"]]
    flags = [FlagRecord.from_dict(row) for row in payload["flags"]]
    questions = [ReviewerQuestion.from_dict(row)
                 for row in payload["reviewer_questions"]]
    evidence_index = index_by(evidence, "evidence_id")

    # --- A. 规格与固定枚举 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 77))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("four_categories", len(CATEGORIES), 4))
    cases.append(_case("category_labels_cover_all",
                       sorted(CATEGORY_LABELS) == sorted(CATEGORIES), True))
    cases.append(_case("three_severities", len(SEVERITIES), 3))
    cases.append(_case("nine_document_sections", len(DOC_SECTIONS), 9))
    cases.append(_case("required_category_sections",
                       REQUIRED_CATEGORY_SECTIONS,
                       ("样本局限", "范围局限", "主观性局限", "版本依赖局限")))

    # --- B. 文本与计数内核（含已知参考值） ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abcd"), 4))
    cases.append(_case("levenshtein_identical", levenshtein("same", "same"), 0))
    cases.append(_case("normalize_text_collapses_space",
                       normalize_text("  a   b  "), "a b"))
    cases.append(_case("normalize_token_strips_separators",
                       normalize_token(" F-01 / x "), "f01x"))
    cases.append(_case("jaccard_known_value",
                       round(jaccard("ab cd", "ab ef"), 6),
                       round(1 / 3, 6)))
    cases.append(_case("jaccard_empty", jaccard("", ""), 0.0))
    cases.append(_case("parse_number_percent", parse_number("12.5%"), 0.125,
                       tolerance=1e-12))
    cases.append(_case("parse_number_invalid", parse_number("n/a"), None))
    cases.append(_case("text_length_ignores_space", text_length(" 样本 局限 "), 5))
    cases.append(_case("safe_ratio_known", safe_ratio(1, 4), 0.25))
    cases.append(_case("safe_ratio_zero_denominator", safe_ratio(3, 0), 0.0))
    cases.append(_case("severity_weight_high", severity_weight("high"), 3))
    cases.append(_case("severity_weight_unknown", severity_weight("severe"), 0))
    cases.append(_case("version_token_found",
                       has_version_token("合成工具 2.1.0 版本"), True))
    cases.append(_case("version_token_absent",
                       has_version_token("合成工具无人为编号"), False))
    cases.append(_case("category_marker_found",
                       category_markers_in("合成样本的纳入范围", "sample"),
                       ["样本", "纳入"]))
    cases.append(_case("category_marker_absent",
                       category_markers_in("合成条目甲", "sample"), []))
    cases.append(_case("is_sha256_hex_true",
                       is_sha256_hex(sha256_text("x")), True))
    cases.append(_case("is_sha256_hex_false", is_sha256_hex("xyz"), False))
    cases.append(_case("round_floats_removes_noise",
                       round_floats({"x": 0.1 + 0.2}),
                       {"x": round(0.1 + 0.2, 12)}))
    cases.append(_case("nearest_identifier_hint",
                       nearest_identifier("SE9", ["SE1", "SE2"]), "SE1"))
    cases.append(_case("nearest_identifier_far",
                       nearest_identifier("ZZZ", ["SE1", "SE2"]), ""))

    # --- C. 并查集内核（flag 与局限连通性统计用） ---
    dsu = DisjointSet()
    for name in ("a", "b", "c", "d"):
        dsu.add(name)
    dsu.union("a", "b")
    dsu.union("c", "d")
    cases.append(_case("dsu_component_count", dsu.component_count(), 2))
    cases.append(_case("dsu_component_sizes", dsu.component_sizes(), [2, 2]))
    cases.append(_case("dsu_union_idempotent", dsu.union("a", "b"), False))
    cases.append(_case("dsu_after_merge", dsu.union("b", "c"), True))
    cases.append(_case("dsu_merged_component_count",
                       dsu.component_count(), 1))

    # --- D. 配置与解析（输入不合规必须抛错，不返回兜底结果） ---
    cases.append(_case("config_defaults",
                       cfg["min_limitations_per_category"], 1))
    cases.append(_case("config_answer_floor", cfg["min_answer_chars"], 12))
    cases.append(_case("invalid_min_per_category_raises", _expect_raises(
        lambda: build_config({"min_limitations_per_category": 0}),
        LimitationsInputError), True))
    cases.append(_case("invalid_completeness_raises", _expect_raises(
        lambda: build_config({"min_completeness_ratio": 1.5}),
        LimitationsInputError), True))
    cases.append(_case("invalid_jaccard_raises", _expect_raises(
        lambda: build_config({"duplicate_statement_jaccard": 0.0}),
        LimitationsInputError), True))
    cases.append(_case("parse_evidence_count", len(evidence), 9))
    cases.append(_case("parse_limitation_count", len(limitations), 8))
    cases.append(_case("parse_flag_count", len(flags), 6))
    cases.append(_case("parse_question_count", len(questions), 6))
    duplicate_ids = copy.deepcopy(payload)
    duplicate_ids["limitations"][1]["limitation_id"] = "SL1"
    cases.append(_case("duplicate_limitation_raises", _expect_raises(
        lambda: parse_limitations(duplicate_ids), LimitationsInputError), True))
    bad_identifier = copy.deepcopy(payload)
    bad_identifier["limitations"][0]["limitation_id"] = "1SL"
    cases.append(_case("invalid_identifier_raises", _expect_raises(
        lambda: parse_limitations(bad_identifier),
        LimitationsInputError), True))

    # --- E. 正常分支：四类齐全、证据绑定、必问项自答、flag 吸收 ---
    coverage = bundle.coverage
    cases.append(_case("normal_blocking_count", len(bundle.blocking()), 0))
    cases.append(_case("normal_warning_codes_include_unused",
                       CODE_EVIDENCE_UNUSED in {v.code
                                                for v in bundle.warnings()},
                       True))
    cases.append(_case("normal_category_count", len(bundle.categories), 4))
    cases.append(_case("normal_categories_covered",
                       coverage.categories_covered, 4))
    cases.append(_case("normal_category_ratio", coverage.category_ratio, 1.0))
    cases.append(_case("normal_limitation_complete",
                       coverage.limitation_complete, 8))
    cases.append(_case("normal_limitation_ratio",
                       coverage.limitation_ratio, 1.0))
    cases.append(_case("normal_question_answered",
                       coverage.question_answered, 6))
    cases.append(_case("normal_flag_active", coverage.flag_active, 5))
    cases.append(_case("normal_flag_absorbed", coverage.flag_absorbed, 5))
    cases.append(_case("normal_flag_ratio", coverage.flag_ratio, 1.0))
    cases.append(_case("normal_evidence_total", coverage.evidence_total, 9))
    cases.append(_case("normal_evidence_used", coverage.evidence_used, 8))
    cases.append(_case("normal_evidence_utilization",
                       round(coverage.evidence_utilization, 6),
                       round(8 / 9, 6)))
    cases.append(_case("normal_citation_total", coverage.citation_total, 9))
    cases.append(_case("normal_evidence_density",
                       round(coverage.evidence_density, 6), 1.125))
    cases.append(_case("normal_weighted_severity",
                       coverage.weighted_severity, 18))
    cases.append(_case("normal_completeness", coverage.completeness_ratio, 1.0))
    cases.append(_case("normal_meets_target", coverage.meets_target, True))
    cases.append(_case("normal_sample_count",
                       category_coverage_by_name(
                           bundle.categories, "sample").limitation_count, 2))
    cases.append(_case("normal_version_weight",
                       category_coverage_by_name(
                           bundle.categories,
                           "version_dependency").weighted_severity, 5))
    cases.append(_case("normal_chain_length", bundle.chain_check["length"], 8))
    cases.append(_case("normal_chain_head_is_sha256",
                       is_sha256_hex(bundle.chain_check["head"]), True))
    cases.append(_case("normal_recompute_ok",
                       bundle.recompute_check["ok"], True))
    cases.append(_case("normal_recompute_checked",
                       bundle.recompute_check["checked_limitations"], 8))
    chain_verify = verify_limitation_chain(
        limitations, bundle.chain_check["genesis"],
        bundle.chain_check["records"])
    cases.append(_case("normal_chain_verifies", chain_verify["ok"], True))
    cases.append(_case("normal_chain_head_matches",
                       chain_verify["head"], bundle.chain_check["head"]))
    tampered = copy.deepcopy(bundle.chain_check["records"])
    tampered[0]["record_hash"] = sha256_text("tampered")
    cases.append(_case("tampered_chain_detected",
                       verify_limitation_chain(
                           limitations, bundle.chain_check["genesis"],
                           tampered)["ok"], False))

    # --- F. 数据模型 JSON 往返 ---
    for label, model in (("evidence", evidence[0]),
                         ("limitation", limitations[0]),
                         ("flag", flags[0]),
                         ("question", questions[0]),
                         ("category", bundle.categories[0]),
                         ("coverage", coverage),
                         ("violation", bundle.violations[0])):
        cases.append(_case(
            f"{label}_roundtrip",
            type(model).from_dict(model.to_dict()).to_dict(),
            model.to_dict()))
    cases.append(_case("bundle_roundtrip",
                       LimitationBundle.from_dict(bundle.to_dict()).to_dict(),
                       bundle.to_dict()))

    # --- G. 四个阻断分支：缺类 / 缺证据 / 缺自答 / 未吸收 flag ---
    missing_category = copy.deepcopy(payload)
    missing_category["limitations"] = [
        row for row in missing_category["limitations"]
        if row["category"] != "sample"]
    cases.append(_case("missing_category_detected", _expect_codes(
        missing_category, cfg, [CODE_CATEGORY_MISSING]), True))
    cases.append(_case("missing_category_raises", _expect_raises(
        lambda: analyze_limitations(missing_category, config=cfg),
        LimitationStructureError), True))

    missing_evidence = copy.deepcopy(payload)
    missing_evidence["limitations"][0]["evidence_ids"] = []
    cases.append(_case("missing_evidence_detected", _expect_codes(
        missing_evidence, cfg, [CODE_EVIDENCE_MISSING]), True))
    cases.append(_case("missing_evidence_raises", _expect_raises(
        lambda: analyze_limitations(missing_evidence, config=cfg),
        LimitationStructureError), True))

    unknown_evidence = copy.deepcopy(payload)
    unknown_evidence["limitations"][0]["evidence_ids"] = ["SE404"]
    cases.append(_case("unknown_evidence_detected", _expect_codes(
        unknown_evidence, cfg, [CODE_EVIDENCE_UNKNOWN]), True))

    blank_answer = copy.deepcopy(payload)
    blank_answer["reviewer_questions"][0]["answer"] = ""
    cases.append(_case("blank_answer_detected", _expect_codes(
        blank_answer, cfg, [CODE_QUESTION_UNANSWERED]), True))
    cases.append(_case("blank_answer_raises", _expect_raises(
        lambda: analyze_limitations(blank_answer, config=cfg),
        LimitationStructureError), True))

    short_answer = copy.deepcopy(payload)
    short_answer["reviewer_questions"][0]["answer"] = "合成答"
    cases.append(_case("short_answer_detected", _expect_codes(
        short_answer, cfg, [CODE_QUESTION_ANSWER_TOO_SHORT]), True))

    unknown_limitation = copy.deepcopy(payload)
    unknown_limitation["reviewer_questions"][0]["limitation_ids"] = ["SL404"]
    cases.append(_case("unknown_question_limitation_detected", _expect_codes(
        unknown_limitation, cfg, [CODE_QUESTION_LIMITATION_UNKNOWN]), True))

    unabsorbed = copy.deepcopy(payload)
    for row in unabsorbed["limitations"]:
        row["flag_ids"] = [fid for fid in row.get("flag_ids", [])
                           if fid != "SFL1"]
    cases.append(_case("unabsorbed_flag_detected", _expect_codes(
        unabsorbed, cfg, [CODE_FLAG_UNABSORBED]), True))
    cases.append(_case("unabsorbed_flag_raises", _expect_raises(
        lambda: analyze_limitations(unabsorbed, config=cfg),
        LimitationStructureError), True))

    unknown_flag = copy.deepcopy(payload)
    unknown_flag["limitations"][0]["flag_ids"] = ["SFL404"]
    cases.append(_case("unknown_flag_detected", _expect_codes(
        unknown_flag, cfg, [CODE_FLAG_UNKNOWN]), True))

    invalid_category = copy.deepcopy(payload)
    invalid_category["limitations"][0]["category"] = "misc"
    cases.append(_case("invalid_category_detected", _expect_codes(
        invalid_category, cfg, [CODE_CATEGORY_INVALID]), True))

    invalid_severity = copy.deepcopy(payload)
    invalid_severity["limitations"][0]["severity"] = "severe"
    cases.append(_case("invalid_severity_detected", _expect_codes(
        invalid_severity, cfg, [CODE_SEVERITY_INVALID]), True))

    empty_limitations = copy.deepcopy(payload)
    empty_limitations["limitations"] = []
    cases.append(_case("no_limitations_detected", _expect_codes(
        empty_limitations, cfg, [CODE_NO_LIMITATIONS]), True))

    empty_questions = copy.deepcopy(payload)
    empty_questions["reviewer_questions"] = []
    cases.append(_case("no_questions_detected", _expect_codes(
        empty_questions, cfg, [CODE_QUESTION_UNANSWERED]), True))

    # --- H. 提醒级检测器与类别措辞 lint ---
    marker_clear = [Limitation(limitation_id="SLX", category="sample",
                               statement="合成条目甲", impact="合成影响",
                               evidence_ids=["SE1"], severity="high")]
    marker_codes = [item.code for item in check_category_markers(marker_clear)]
    cases.append(_case("category_marker_warning",
                       CODE_CATEGORY_MARKER_MISSING in marker_codes, True))
    marker_present = [Limitation(limitation_id="SLY", category="sample",
                                 statement="合成样本纳入范围", impact="合成影响",
                                 evidence_ids=["SE1"], severity="high")]
    cases.append(_case("category_marker_ok",
                       check_category_markers(marker_present), []))

    mismatch_limitation = Limitation(
        limitation_id="SLZ", category="scope", statement="合成范围条目",
        impact="合成影响", evidence_ids=["SE1"], severity="high",
        flag_ids=["SFLZ"])
    mismatch_flag = FlagRecord(flag_id="SFLZ", category="sample",
                               severity="high", statement="合成 flag",
                               evidence_ids=["SE1"], active=True)
    mismatch_codes = [item.code for item in check_flags(
        [mismatch_flag], [mismatch_limitation], evidence_index)]
    cases.append(_case("flag_category_mismatch_warning",
                       CODE_FLAG_CATEGORY_MISMATCH in mismatch_codes, True))

    duplicate_limitations = [
        Limitation(limitation_id="SLA", category="sample",
                   statement="合成重复陈述", impact="合成影响",
                   evidence_ids=["SE1"], severity="high"),
        Limitation(limitation_id="SLB", category="sample",
                   statement="合成重复陈述", impact="合成影响",
                   evidence_ids=["SE1"], severity="high"),
    ]
    duplicate_codes = [item.code for item in check_duplicates(
        duplicate_limitations, [], cfg)]
    cases.append(_case("duplicate_limitation_warning",
                       CODE_LIMITATION_DUPLICATE in duplicate_codes, True))

    # --- I. 渲染、结构化产物与探针 ---
    empty_ctx = argparse.Namespace(data_origins=[])
    document = render_document_md(bundle, {"records": [], "targets": []},
                                  empty_ctx)
    cases.append(_case("document_all_sections",
                       all(f"## {index}. {title}" in document
                           for index, title in enumerate(DOC_SECTIONS, 1)),
                       True))
    cases.append(_case("document_required_categories",
                       all(title in document
                           for title in REQUIRED_CATEGORY_SECTIONS), True))
    cases.append(_case("document_lists_every_limitation",
                       all(item.limitation_id in document
                           for item in limitations), True))
    cases.append(_case("document_lists_every_question",
                       all(item.question_id in document
                           for item in questions), True))
    cases.append(_case("document_states_data_origin",
                       "数据来源" in document, True))
    cases.append(_case("document_has_binding_section",
                       "证据绑定表" in document
                       and len(render_binding_rows(bundle)) == 9, True))
    cases.append(_case("document_flags_listed",
                       all(flag.flag_id in document for flag in flags), True))

    matrix = render_matrix_payload(bundle, {"records": [], "targets": []},
                                   empty_ctx)
    required_matrix_keys = ("coverage", "categories", "limitations", "flags",
                            "questions", "evidence", "violations",
                            "chain_check", "recompute_check")
    cases.append(_case("matrix_required_keys",
                       all(key in matrix for key in required_matrix_keys),
                       True))
    cases.append(_case("matrix_category_count", len(matrix["categories"]), 4))
    cases.append(_case("matrix_coverage_matches",
                       matrix["coverage"], coverage.to_dict()))
    cases.append(_case("matrix_category_order",
                       matrix["category_order"], list(CATEGORIES)))

    binding_rows = render_binding_rows(bundle)
    cases.append(_case("binding_rows_count", len(binding_rows), 9))
    cases.append(_case("binding_fields_complete",
                       set(BINDING_FIELDS).issubset(set(binding_rows[0])),
                       True))
    cases.append(_case("binding_every_limitation_covered",
                       {row["limitation_id"] for row in binding_rows}
                       == {item.limitation_id for item in limitations}, True))

    qa_records = render_qa_records(bundle)
    cases.append(_case("qa_records_count", len(qa_records), 6))
    cases.append(_case("qa_all_answered",
                       all(record["status"] == "answered"
                           for record in qa_records), True))
    qa_check = verify_qa_chain(qa_records, bundle.chain_check["genesis"])
    cases.append(_case("qa_chain_verifies", qa_check["ok"], True))
    cases.append(_case("qa_chain_length", qa_check["length"], 6))
    broken_qa = copy.deepcopy(qa_records)
    broken_qa[0]["status"] = "unanswered"
    cases.append(_case("qa_chain_tamper_detected",
                       verify_qa_chain(
                           broken_qa, bundle.chain_check["genesis"])["ok"],
                       False))

    probes = run_detector_probes(payload, cfg)
    cases.append(_case("probe_count", probes["probe_count"], 4))
    cases.append(_case("probes_all_fired", probes["all_fired"], True))
    cases.append(_case("probe_expected_codes",
                       [item["expected_code"] for item in probes["probes"]],
                       [CODE_CATEGORY_MISSING, CODE_EVIDENCE_MISSING,
                        CODE_QUESTION_UNANSWERED, CODE_FLAG_UNABSORBED]))

    cases.append(_case("selftest_count_ge_40", len(cases) >= 40, True))
    summary = render_self_test_payload(cases)
    cases.append(_case("selftest_payload_consistent",
                       summary["total"] == len(cases)
                       and summary["passed"] == summary["total"], True))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step077(Step):
    """077 limitations_section：四类局限覆盖、证据绑定与必问项自答校验。"""

    SPEC_NUM = 77  # 与 steps_data.py 的 num=77 对应（审计按字面量校验）
    requires_human = True
    description = ("把结构化局限条目、研究 flag、证据登记与审稿人必问项转成"
                   "可校验的四类覆盖矩阵：缺类、缺证据绑定、缺自答、"
                   "激活 flag 未吸收均阻断，并渲染局限性章节稿；"
                   "章节稿仍需作者确认后才可定稿")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: LimitationBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.probes: dict[str, Any] = {}
        self.violation_summary: dict[str, int] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.bundle = analyze_limitations(self.payload, config=self.config)
        self.upstream = collect_upstream_refs(self.ctx, self.payload)
        self.cases = self_test()
        self.probes = run_detector_probes(self.payload, self.config)
        self.violation_summary = summarize_violation_codes(self.bundle)

    def _write(self) -> list[Any]:
        assert self.bundle is not None
        store = self.store
        return [
            store.write_text(
                ARTIFACT_MAIN,
                render_document_md(self.bundle, self.upstream, self.ctx)),
            store.write_json(
                ARTIFACT_MATRIX,
                render_matrix_payload(self.bundle, self.upstream, self.ctx)),
            store.write_csv(
                ARTIFACT_BINDINGS,
                render_binding_rows(self.bundle),
                fieldnames=list(BINDING_FIELDS)),
            store.write_jsonl(
                ARTIFACT_QA,
                render_qa_records(self.bundle)),
            store.write_json(ARTIFACT_SELFTEST,
                             render_self_test_payload(self.cases)),
            store.write_json(
                ARTIFACT_VERIFICATION,
                render_verification_payload(self.bundle, self.upstream,
                                            self.cases, self.probes,
                                            self.violation_summary)),
        ]

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstreams=list(DEFAULT_UPSTREAM_TARGETS))
        self._load()
        written = self._write()
        assert self.bundle is not None
        coverage = self.bundle.coverage
        return self.ctx.result(
            artifacts=written,
            metrics={
                "limitation_count": coverage.limitation_total,
                "limitation_complete": coverage.limitation_complete,
                "category_total": coverage.category_total,
                "categories_covered": coverage.categories_covered,
                "category_ratio": round(coverage.category_ratio, 6),
                "question_count": coverage.question_total,
                "question_answered": coverage.question_answered,
                "question_ratio": round(coverage.question_ratio, 6),
                "flag_count": coverage.flag_total,
                "flag_active": coverage.flag_active,
                "flag_absorbed": coverage.flag_absorbed,
                "flag_ratio": round(coverage.flag_ratio, 6),
                "evidence_total": coverage.evidence_total,
                "evidence_used": coverage.evidence_used,
                "evidence_utilization": round(
                    coverage.evidence_utilization, 6),
                "citation_total": coverage.citation_total,
                "evidence_density": round(coverage.evidence_density, 6),
                "weighted_severity": coverage.weighted_severity,
                "completeness_ratio": round(coverage.completeness_ratio, 6),
                "meets_target": coverage.meets_target,
                "blocking_count": len(self.bundle.blocking()),
                "warning_count": len(self.bundle.warnings()),
                "chain_length": self.bundle.chain_check.get("length", 0),
                "chain_ok": self.bundle.chain_check.get("ok", False),
                "recompute_ok": self.bundle.recompute_check.get("ok", False),
                "detector_probes_fired": self.probes.get("all_fired", False),
                "upstream_available": self.upstream["available"],
                "upstream_unavailable": self.upstream["unavailable"],
                "self_test_passed": sum(1 for item in self.cases
                                        if item["passed"]),
                "self_test_total": len(self.cases),
                "requires_human_review": True,
                "data_origin": "SYNTHETIC_SELFTEST"
                               if self.bundle.synthetic
                               else "RESEARCHER_INPUT",
            },
            note=("四类局限必须齐全、每条局限必须有已登记证据、每个必问项必须"
                  "先自答、激活 flag 必须被吸收；任一条不满足即阻断。"
                  "生成的章节稿仍需作者确认，程序不代写局限判断"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main_text = self.store.read_text(ARTIFACT_MAIN)
        matrix = self.store.read_json(ARTIFACT_MATRIX)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        bindings = io.read_csv(self.store.resolve(ARTIFACT_BINDINGS))
        qa_records = io.read_jsonl(self.store.resolve(ARTIFACT_QA))

        config = dict(matrix.get("config", {}))
        evidence = [EvidenceItem.from_dict(row)
                    for row in matrix.get("evidence", [])]
        limitations = [Limitation.from_dict(row)
                       for row in matrix.get("limitations", [])]
        flags = [FlagRecord.from_dict(row)
                 for row in matrix.get("flags", [])]
        questions = [ReviewerQuestion.from_dict(row)
                     for row in matrix.get("questions", [])]
        categories = [CategoryCoverage.from_dict(row)
                      for row in matrix.get("categories", [])]
        stored_coverage = dict(matrix.get("coverage", {}))
        evidence_index = index_by(evidence, "evidence_id")
        limitation_index = index_by(limitations, "limitation_id")

        required_keys = (
            "config", "categories", "coverage", "evidence", "limitations",
            "flags", "questions", "violations", "chain_check",
            "recompute_check", "upstream_cross_references", "data_origins",
        )
        checks.append(Check(
            "coverage_matrix_schema_complete",
            all(key in matrix for key in required_keys)
            and int(stored_coverage.get("limitation_total", -1))
            == len(limitations)
            and int(stored_coverage.get("question_total", -1)) == len(questions)
            and matrix.get("category_order") == list(CATEGORIES),
            f"覆盖矩阵含 {sum(1 for k in required_keys if k in matrix)}"
            f"/{len(required_keys)} 个必需字段，局限 {len(limitations)} 条、"
            f"必问项 {len(questions)} 条",
            ARTIFACT_MATRIX))

        sections_ok = all(f"## {index}. {title}" in main_text
                          for index, title in enumerate(DOC_SECTIONS, 1))
        categories_ok = all(title in main_text
                            for title in REQUIRED_CATEGORY_SECTIONS)
        checks.append(Check(
            "limitations_document_sections_complete",
            sections_ok and categories_ok,
            f"章节稿含 {sum(1 for t in DOC_SECTIONS if t in main_text)}"
            f"/{len(DOC_SECTIONS)} 个规定章节，四类小节齐全={categories_ok}",
            ARTIFACT_MAIN))

        min_per_category = int(config.get("min_limitations_per_category", 1))
        category_ok = (
            [item.category for item in categories] == list(CATEGORIES)
            and all(item.covered and item.limitation_count >= min_per_category
                    for item in categories))
        checks.append(Check(
            "four_categories_covered",
            bool(categories) and category_ok,
            f"四类覆盖 {sum(1 for c in categories if c.covered)}/4，"
            f"每类下限 {min_per_category} 条",
            ARTIFACT_MATRIX))

        complete_recomputed = sum(
            1 for item in limitations
            if limitation_is_complete(item, evidence_index, config))
        evidence_ok = bool(limitations) and all(
            item.evidence_ids
            and all(normalize_token(eid) in evidence_index
                    for eid in item.evidence_ids)
            for item in limitations)
        checks.append(Check(
            "every_limitation_has_registered_evidence",
            evidence_ok
            and complete_recomputed
            == int(stored_coverage.get("limitation_complete", -1)),
            f"{len(limitations)} 条局限全部引用已登记证据，"
            f"完整局限复算 {complete_recomputed} 条",
            ARTIFACT_MATRIX))

        expected_pairs = {(item.limitation_id, eid)
                          for item in limitations for eid in item.evidence_ids}
        actual_pairs = {(row.get("limitation_id", ""),
                         row.get("evidence_id", "")) for row in bindings}
        locator_ok = all(
            (evidence_by_id(evidence, row.get("evidence_id", "")).locator
             if evidence_by_id(evidence, row.get("evidence_id", ""))
             else "") == row.get("evidence_locator", "")
            for row in bindings)
        checks.append(Check(
            "evidence_binding_csv_matches_registry",
            bool(bindings) and actual_pairs == expected_pairs
            and len(bindings) == len(expected_pairs) and locator_ok,
            f"绑定表 {len(bindings)} 行，"
            f"与 JSON 的 {len(expected_pairs)} 对（局限, 证据）逐条一致，"
            f"定位符一致={locator_ok}",
            ARTIFACT_BINDINGS))

        answered_recomputed = sum(
            1 for item in questions
            if question_is_answered(item, limitation_index, evidence_index,
                                    config))
        checks.append(Check(
            "reviewer_questions_all_answered",
            bool(questions) and answered_recomputed == len(questions)
            and answered_recomputed
            == int(stored_coverage.get("question_answered", -1)),
            f"{len(questions)} 个必问项复算已自答 {answered_recomputed} 个，"
            f"答句下限 {config.get('min_answer_chars')} 字",
            ARTIFACT_MATRIX))

        genesis = str(matrix.get("chain_check", {}).get("genesis", ""))
        qa_check = verify_qa_chain(qa_records, genesis)
        checks.append(Check(
            "reviewer_qa_chain_verified",
            len(qa_records) == len(questions) and qa_check["ok"]
            and all(row.get("status") == "answered" for row in qa_records),
            f"必问项审计 {len(qa_records)} 条，哈希链"
            f"{'一致' if qa_check['ok'] else '不一致'}，"
            f"全部状态 answered="
            f"{all(row.get('status') == 'answered' for row in qa_records)}",
            ARTIFACT_QA))

        ids_in_document = all(item.limitation_id in main_text
                              for item in limitations) and all(
            item.question_id in main_text for item in questions)
        checks.append(Check(
            "document_lists_every_record",
            bool(limitations) and bool(questions) and ids_in_document,
            f"章节稿逐条列出 {len(limitations)} 条局限与 "
            f"{len(questions)} 个必问项编号",
            ARTIFACT_MAIN))

        blocking_from_matrix = [row for row in matrix.get("violations", [])
                                if row.get("severity") == SEVERITY_BLOCKING]
        counts_consistent = (
            len(matrix.get("violations", []))
            == int(verification.get("blocking_count", -1))
            + int(verification.get("warning_count", -1)))
        checks.append(Check(
            "no_blocking_defects_remain",
            bool(limitations) and not blocking_from_matrix
            and int(verification.get("blocking_count", -1)) == 0
            and not verification.get("blocking_codes")
            and counts_consistent,
            f"阻断级缺陷 {verification.get('blocking_count')} 条，"
            f"提醒级 {verification.get('warning_count')} 条，"
            f"违规计数一致={counts_consistent}",
            ARTIFACT_VERIFICATION))

        chain = matrix.get("chain_check", {})
        fresh_chain = verify_limitation_chain(
            limitations, str(chain.get("genesis", "")),
            matrix.get("chain_records", []))
        checks.append(Check(
            "limitation_chain_recomputable",
            bool(chain.get("ok")) and fresh_chain["ok"]
            and fresh_chain["head"] == chain.get("head")
            and fresh_chain["length"] == len(limitations),
            f"局限链 {fresh_chain['length']} 条，链头重算"
            f"{'一致' if fresh_chain['head'] == chain.get('head') else '不一致'}",
            ARTIFACT_MATRIX))

        recompute = matrix.get("recompute_check", {})
        checks.append(Check(
            "independent_recompute_passed",
            bool(recompute.get("ok"))
            and int(recompute.get("checked_limitations", 0)) == len(limitations)
            and int(recompute.get("checked_questions", 0)) == len(questions),
            f"独立重算 {recompute.get('checked_limitations', 0)} 条局限、"
            f"{recompute.get('checked_questions', 0)} 个必问项，"
            f"差异 {len(recompute.get('mismatches', []))} 项",
            ARTIFACT_MATRIX))

        probes = verification.get("detector_probes", {})
        checks.append(Check(
            "detector_probes_all_fired",
            int(probes.get("probe_count", 0)) >= 4
            and bool(probes.get("all_fired"))
            and all(item.get("fired") for item in probes.get("probes", [])),
            f"{probes.get('fired_count', 0)}/{probes.get('probe_count', 0)}"
            " 个破坏性探针均触发预期阻断代码",
            ARTIFACT_VERIFICATION))

        refs = matrix.get("upstream_cross_references", {})
        ref_records = refs.get("records", [])
        checks.append(Check(
            "upstream_references_recorded",
            len(ref_records) == len(DEFAULT_UPSTREAM_TARGETS)
            and all("reason" in row for row in ref_records)
            and int(refs.get("available", 0)) + int(refs.get("unavailable", 0))
            == len(ref_records),
            f"上游 {len(ref_records)} 个目标登记可用 "
            f"{refs.get('available')} / 不可用 {refs.get('unavailable')}",
            ARTIFACT_MATRIX))

        origin = str(matrix.get("data_origin", ""))
        checks.append(Check(
            "report_declares_data_origin",
            origin in main_text and "数据来源" in main_text
            and any(item.get("origin") == origin
                    for item in matrix.get("data_origins", [])),
            f"章节稿与 JSON 一致声明数据来源 {origin}",
            ARTIFACT_MAIN))

        fresh_categories = compute_categories(limitations, config)
        fresh_coverage = compute_coverage(limitations, flags, questions,
                                          evidence, fresh_categories, config)
        checks.append(Check(
            "coverage_recomputed_from_artifact",
            round_floats(fresh_coverage.to_dict())
            == round_floats(stored_coverage),
            f"从产物重算四类覆盖 {fresh_coverage.categories_covered}/4、"
            f"总完整率 {fresh_coverage.completeness_ratio:.3f}、"
            f"证据使用率 {fresh_coverage.evidence_utilization:.3f}",
            ARTIFACT_MATRIX))

        selftest = verification.get("self_test", {})
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.cases) and all(item["passed"] for item in self.cases)
            and int(selftest.get("total", 0)) == len(self.cases)
            and int(selftest.get("passed", -1)) == len(self.cases)
            and len(self.cases) >= 40,
            f"内嵌自测 {selftest.get('passed')}/{selftest.get('total')} 通过",
            ARTIFACT_SELFTEST))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step077


# ---------------------------------------------------------------------------
# 13. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 077 limitations_section：四类局限覆盖与必问项自答校验")
    parser.add_argument("--self-test", action="store_true",
                        help="运行本模块内置的确定性自测（不需要外部文件）")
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
        failed = [item for item in cases if not item["passed"]]
        for item in failed:
            print(f"FAIL {item['name']}: actual={item['actual']!r} "
                  f"expected={item['expected']!r}")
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
