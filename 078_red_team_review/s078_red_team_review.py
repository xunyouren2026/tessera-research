# -*- coding: utf-8 -*-
"""步骤 078/100 · red_team_review（同组红队审阅：挑过度推断）。

规格唯一来源：项目根 steps_data.py 的 num=78 记录，本模块不另写一套规格。
    职责  : 同组红队审阅：挑过度推断
    输入  : 076/077（讨论稿 / 局限性）
    输出  : 红队意见清单
    产物  : outputs/078_redteam.md
    验收  : 每条过度推断有位置与改法；区分「证据不支持」与「表述过强」
    技能  : G4（写作审阅）+ K9（主张强度匹配）

本模块把「红队挑过度推断」转成可复算的强度匹配计算，真实完成的工作：

    1. 主张强度分级：把待审表述的主张强度落到有序等级 L1..L4（描述 / 关联 /
       比较 / 因果外推）。等级是方法学枚举，不是对研究结论的价值判断；文本
       里出现什么等级由输入记录给出，程序不自行猜测。
    2. 证据可支撑上限：证据库逐条登记「该证据最多能支撑到哪一级」。等级 0
       表示该证据已登记但不能支撑任何强度主张（例如仅作记录用途）。
    3. 三类判定：程序逐条比对主张强度与所引证据的可支撑上限——
         * 证据不支持：未引用任何证据，或引用了证据库里不存在的编号；
         * 表述过强：证据存在且已登记，但主张强度高于证据上限；
         * 匹配：主张强度不高于证据上限，放行。
       两类问题在产物里分成两个独立章节、两套计数，绝不混为一谈。
    4. 位置锚点校验：每条表述必须带章节、段落与原文引句；引句长度低于下限、
       章节缺失、以及「给出字符区间但与引句长度不自洽」都会被检出。位置缺失
       的表述无法交付给作者修改，因此是阻断项而不是提醒项。
    5. 改法生成与校验：表述过强一律给出「降到哪一级」的目标等级与改写指令；
       证据不支持一律给出「补已登记证据或删除该断言」的指令。配置要求作者
       提供改写句时（require_rewrite），缺改写句记为阻断项，避免出现
       「只判不修」的意见清单。
    6. 强度匹配矩阵与一致性统计：4 个主张等级 × 5 个支撑等级（含 0）的计数
       矩阵、二次加权 kappa（度量系统性高报的程度）、平均高报档位、问题构成
       比、位置完整率、改法完整率全部由输入重算，矩阵与逐条意见可互相校验。
    7. 三份独立核验：意见记录串 SHA-256 哈希链并独立重算比对；用同一份输入
       重跑完整分析，逐字段比对判定、矩阵、统计、链头与违规清单；再做五个
       「故意破坏」探针（抽掉证据引用 / 抬高主张强度 / 抹掉位置 / 抹掉改写
       句 / 伪造证据编号），证明判定器确实会触发而不是恒返回放行。
    8. 多格式渲染：主产物红队意见清单（Markdown，含口径总览、强度矩阵、
       证据不支持清单、表述过强清单、逐条意见与改法、放行表述、证据使用、
       复核血缘）+ 强度匹配矩阵 JSON + 逐条意见 JSONL（带哈希链）+ 判定明细
       CSV + 自测记录 + 核验记录。

它明确不做、也绝不伪装做的事：
    * 不替作者改写论文句子；改写句只能来自输入记录，程序只生成改法指令；
    * 不判断研究本身是否成立，只判断「这句话的强度是否超过它引用的证据」；
    * 不把「意见清单生成完毕」说成「论文已通过红队审阅」；处置仍归作者与
      同组审阅人；
    * 不在代码正文里写死任何研究结论、方向名、p 值、样本量或效应量；
    * 不把合成自检材料当作科研证据，selftest 产物携带 SYNTHETIC 血缘标记；
    * 不把缺失的上游步骤（076/077）当作失败：可用则登记，不可用如实记因；
    * 不把编号不小于本步的步骤当作上游读取；
    * 缺输入时由框架抛 EvidenceError 阻塞，绝不兜底造假数据。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 078_red_team_review/s078_red_team_review.py --self-test
    python 078_red_team_review/s078_red_team_review.py --selftest
    python -m research_agent run 078 --selftest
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

# 本实现文件位于步骤自己的文件夹内（078_red_team_review/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
# 缺输入一律由框架抛 EvidenceError；此处只是保持与其他步骤一致的导入契约。
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的枚举（方法学阈值可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 78
SLUG = "red_team_review"

INPUT_NAME = "078_input"

ARTIFACT_MAIN = "078_redteam.md"
ARTIFACT_MATRIX = "078_strength_matrix.json"
ARTIFACT_ISSUES = "078_issues.jsonl"
ARTIFACT_CLAIMS = "078_claim_verdicts.csv"
ARTIFACT_SELFTEST = "078_self_test.json"
ARTIFACT_VERIFICATION = "078_verification.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 主张强度：有序等级，1 最弱、4 最强。等级名称是方法学标签，
# 用来描述「这句话主张了什么类型的关系」，不评价该研究是否有价值。
STRENGTH_DESCRIPTIVE = 1
STRENGTH_ASSOCIATIONAL = 2
STRENGTH_COMPARATIVE = 3
STRENGTH_CAUSAL = 4
MIN_CLAIM_STRENGTH = STRENGTH_DESCRIPTIVE
MAX_CLAIM_STRENGTH = STRENGTH_CAUSAL
MIN_SUPPORT_STRENGTH = 0           # 0 = 已登记但不能支撑任何主张
MAX_SUPPORT_STRENGTH = STRENGTH_CAUSAL
CLAIM_STRENGTHS = (1, 2, 3, 4)
SUPPORT_STRENGTHS = (0, 1, 2, 3, 4)

STRENGTH_LABELS = {
    1: "描述性",
    2: "关联性",
    3: "比较性",
    4: "因果或外推性",
}
STRENGTH_CODES = {level: f"L{level}" for level in CLAIM_STRENGTHS}
STRENGTH_SHORT = {1: "描述", 2: "关联", 3: "比较", 4: "因果外推", 0: "不支撑"}

# 输入里允许的强度书写别名（解析时统一成整数等级）。
STRENGTH_ALIASES: dict[str, int] = {
    "0": 0, "l0": 0, "level0": 0, "none": 0, "no_support": 0,
    "不支撑": 0, "无": 0,
    "1": 1, "l1": 1, "level1": 1, "descriptive": 1, "描述": 1, "描述性": 1,
    "2": 2, "l2": 2, "level2": 2, "associational": 2, "association": 2,
    "关联": 2, "关联性": 2,
    "3": 3, "l3": 3, "level3": 3, "comparative": 3, "comparison": 3,
    "比较": 3, "比较性": 3,
    "4": 4, "l4": 4, "level4": 4, "causal": 4, "causal_generalization": 4,
    "因果": 4, "因果外推": 4, "因果或外推性": 4,
}

# 判定枚举：三类判定 + 输入材料本身不合规时的占位判定。
VERDICT_CLEARED = "cleared"
VERDICT_OVERSTATED = "overstated"
VERDICT_UNSUPPORTED = "evidence_unsupported"
VERDICT_INVALID = "invalid_strength"

VERDICT_LABELS = {
    VERDICT_CLEARED: "匹配",
    VERDICT_OVERSTATED: "表述过强",
    VERDICT_UNSUPPORTED: "证据不支持",
    VERDICT_INVALID: "强度等级非法",
}
VERDICT_RANK = {
    VERDICT_UNSUPPORTED: 0,
    VERDICT_OVERSTATED: 1,
    VERDICT_INVALID: 2,
    VERDICT_CLEARED: 3,
}

# 两类问题分开计数、分章节呈现：这正是本步验收要求的「区分」。
ISSUE_CLASS_UNSUPPORTED = "evidence_unsupported"
ISSUE_CLASS_OVERSTATED = "overstated"
ISSUE_CLASSES = (ISSUE_CLASS_UNSUPPORTED, ISSUE_CLASS_OVERSTATED)
ISSUE_CLASS_LABELS = {
    ISSUE_CLASS_UNSUPPORTED: "证据不支持",
    ISSUE_CLASS_OVERSTATED: "表述过强",
}
ISSUE_CLASS_ORDER = {
    ISSUE_CLASS_UNSUPPORTED: 0,
    ISSUE_CLASS_OVERSTATED: 1,
}

SEVERITIES = ("high", "medium", "low")
SEVERITY_WEIGHTS = {"high": 3, "medium": 2, "low": 1}
SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}

SEVERITY_BLOCKING = "blocking"
SEVERITY_WARNING = "warning"
VIOLATION_RANK = {SEVERITY_BLOCKING: 0, SEVERITY_WARNING: 1}

# 违规代码（机器可读；渲染与验收都按代码核对）。
CODE_NO_CLAIMS = "NO_CLAIMS"
CODE_NO_EVIDENCE = "NO_EVIDENCE"
CODE_CLAIM_ID_INVALID = "CLAIM_ID_INVALID"
CODE_CLAIM_ID_DUPLICATE = "CLAIM_ID_DUPLICATE"
CODE_CLAIM_TEXT_EMPTY = "CLAIM_TEXT_EMPTY"
CODE_CLAIM_STRENGTH_INVALID = "CLAIM_STRENGTH_INVALID"
CODE_EVIDENCE_ID_INVALID = "EVIDENCE_ID_INVALID"
CODE_EVIDENCE_ID_DUPLICATE = "EVIDENCE_ID_DUPLICATE"
CODE_EVIDENCE_STRENGTH_INVALID = "EVIDENCE_STRENGTH_INVALID"
CODE_LOCATION_SECTION_MISSING = "LOCATION_SECTION_MISSING"
CODE_LOCATION_QUOTE_MISSING = "LOCATION_QUOTE_MISSING"
CODE_LOCATION_QUOTE_TOO_SHORT = "LOCATION_QUOTE_TOO_SHORT"
CODE_LOCATION_PARAGRAPH_INVALID = "LOCATION_PARAGRAPH_INVALID"
CODE_LOCATION_SPAN_MISMATCH = "LOCATION_SPAN_MISMATCH"
CODE_LOCATION_SPAN_INCOMPLETE = "LOCATION_SPAN_INCOMPLETE"
CODE_EVIDENCE_NO_CITATION = "EVIDENCE_NO_CITATION"
CODE_EVIDENCE_UNKNOWN = "EVIDENCE_UNKNOWN"
CODE_OVERSTATED = "OVERSTATED"
CODE_FIX_MISSING = "FIX_MISSING"
CODE_FIX_TARGET_INVALID = "FIX_TARGET_INVALID"
CODE_ABSOLUTE_WORDING = "ABSOLUTE_WORDING"
CODE_EVIDENCE_ORPHAN = "EVIDENCE_ORPHAN"
CODE_CLAIM_DUPLICATE = "CLAIM_DUPLICATE"
CODE_DISPOSITION_INVALID = "DISPOSITION_INVALID"
CODE_REJECTION_WITHOUT_REASON = "REJECTION_WITHOUT_REASON"
CODE_LIMITATION_LINK_UNKNOWN = "LIMITATION_LINK_UNKNOWN"

DEFAULT_CONFIG: dict[str, Any] = {
    "min_quote_chars": 6,
    "high_gap": 2,
    "require_rewrite": False,
    "min_rewrite_chars": 4,
    "duplicate_claim_jaccard": 0.92,
}

# 报告固定章节（顺序即编号）。
DOC_SECTIONS = (
    "口径与总览",
    "强度匹配矩阵",
    "证据不支持清单",
    "表述过强清单",
    "逐条意见与改法",
    "已放行表述",
    "证据使用与未引用证据",
    "复核与数据血缘",
)

ISSUE_FIELDS = (
    "issue_id", "claim_id", "issue_class", "reason_code", "severity",
    "asserted_strength", "supported_strength", "gap", "section", "paragraph",
    "quote", "char_start", "char_end", "evidence_ids", "action",
    "target_strength", "directive", "rewrite", "status", "detail",
    "prev_hash", "record_hash",
)

CLAIM_FIELDS = (
    "claim_id", "verdict", "asserted_strength", "supported_strength", "gap",
    "issue_id", "issue_class", "severity", "evidence_ids", "location",
)

# 通用占绝对化措辞词表：只用于提醒级 lint，不参与强度判定。
ABSOLUTE_MARKERS = (
    "所有", "任何", "必然", "完全", "始终", "一律", "全部", "无一例外",
    "无论", "always", "every", "never", "completely",
)

# 处置状态：红队清单交给作者后由人工推进，程序只记录，不代为关闭。
DISPOSITIONS = ("open", "revised", "rejected")
DISPOSITION_LABELS = {"open": "待处理", "revised": "已修订", "rejected": "已驳回"}

IDENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")
WORKSPACE_RE = re.compile(r"[\s_\-–—/\\.,;:()\[\]{}]+")
NUMERIC_TOKEN_RE = re.compile(
    r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

# 可选上游步骤：本步规格输入为 076/077，全部按可选读取。
DEFAULT_UPSTREAM_TARGETS = (76, 77)


# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「研究材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class RedTeamInputError(ValueError):
    """078_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class StrengthModelError(ValueError):
    """强度等级模型不成立（等级越界 / 支撑上限不可比较）。"""


class LocationAnchorError(ValueError):
    """位置锚点非法（缺章节 / 引句过短 / 字符区间与引句不自洽）。"""


class ReviewStructureError(RuntimeError):
    """意见清单存在阻断级缺陷，整步判定不合格（携带全部违规记录）。"""

    def __init__(self, message: str,
                 violations: Sequence["Violation"] | None = None) -> None:
        super().__init__(message)
        self.violations: list[Violation] = list(violations or [])

    def codes(self) -> list[str]:
        return sorted({item.code for item in self.violations
                       if item.severity == SEVERITY_BLOCKING})


class RecomputeMismatchError(RuntimeError):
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
        if text in ("1", "true", "yes", "y", "on", "是", "启用"):
            return True
        if text in ("0", "false", "no", "n", "off", "否", "关闭"):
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
class LocationAnchor:
    """一条表述在稿件中的位置：章节 + 段落 + 原文引句（可选字符区间）。"""

    section: str = ""
    paragraph: int | None = None
    quote: str = ""
    char_start: int | None = None
    char_end: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "paragraph": self.paragraph,
            "quote": self.quote,
            "char_start": self.char_start,
            "char_end": self.char_end,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LocationAnchor":
        return cls(
            section=str(payload.get("section") or "").strip(),
            paragraph=_as_optional_int(payload.get("paragraph")),
            quote=str(payload.get("quote") or ""),
            char_start=_as_optional_int(payload.get("char_start")),
            char_end=_as_optional_int(payload.get("char_end")),
        )

    def has_span(self) -> bool:
        return self.char_start is not None and self.char_end is not None

    def span_length(self) -> int | None:
        if not self.has_span():
            return None
        return int(self.char_end) - int(self.char_start)

    def has_quote(self) -> bool:
        return bool(normalize_text(self.quote))

    def is_complete(self, min_quote_chars: int) -> bool:
        """章节非空、段落合法（给了就必须 ≥1）、引句达到长度下限。"""
        if not normalize_text(self.section):
            return False
        if self.paragraph is not None and self.paragraph < 1:
            return False
        if text_length(self.quote) < int(min_quote_chars):
            return False
        return True

    def render(self) -> str:
        """渲染成可检索的位置串；缺项显式写「缺」。"""
        section = self.section or "缺章节"
        paragraph = (f"第 {self.paragraph} 段" if self.paragraph is not None
                     else "段号未给")
        quote = display_text(self.quote) or "缺引句"
        span = ""
        if self.has_span():
            span = f" [{self.char_start},{self.char_end})"
        return f"§{section} · {paragraph} · 「{quote}」{span}"


@dataclass
class SupportEvidence:
    """一条证据登记：它最多能把主张支撑到哪一级（0 = 不支撑任何主张）。"""

    evidence_id: str
    source_step: int | None = None
    locator: str = ""
    kind: str = ""
    max_strength: int | None = None
    description: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_step": self.source_step,
            "locator": self.locator,
            "kind": self.kind,
            "max_strength": self.max_strength,
            "max_strength_code": STRENGTH_CODES.get(self.max_strength or 0, "")
            if self.max_strength is not None else "",
            "description": self.description,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupportEvidence":
        return cls(
            evidence_id=str(payload.get("evidence_id", "")).strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            locator=str(payload.get("locator") or ""),
            kind=str(payload.get("kind") or ""),
            max_strength=_as_optional_int(payload.get("max_strength")),
            description=str(payload.get("description") or ""),
            note=str(payload.get("note") or ""),
        )

    def strength_is_valid(self) -> bool:
        return (self.max_strength is not None
                and MIN_SUPPORT_STRENGTH <= int(self.max_strength)
                <= MAX_SUPPORT_STRENGTH)


@dataclass
class ClaimRecord:
    """一条待审表述：文本 + 位置锚点 + 所引证据 + 声称的主张强度。"""

    claim_id: str
    text: str = ""
    location: LocationAnchor = field(default_factory=LocationAnchor)
    evidence_ids: list[str] = field(default_factory=list)
    asserted_strength: int | None = None
    limitation_ids: list[str] = field(default_factory=list)
    rewrite: str = ""
    disposition: str = "open"
    source_step: int | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "location": self.location.to_dict(),
            "location_rendered": self.location.render(),
            "evidence_ids": list(self.evidence_ids),
            "asserted_strength": self.asserted_strength,
            "asserted_code": STRENGTH_CODES.get(
                self.asserted_strength or 0, "") if self.asserted_strength else "",
            "limitation_ids": list(self.limitation_ids),
            "rewrite": self.rewrite,
            "disposition": self.disposition,
            "source_step": self.source_step,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimRecord":
        raw_location = payload.get("location")
        location = (LocationAnchor.from_dict(raw_location)
                    if isinstance(raw_location, Mapping)
                    else LocationAnchor())
        return cls(
            claim_id=str(payload.get("claim_id", "")).strip(),
            text=str(payload.get("text") or ""),
            location=location,
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            asserted_strength=_as_optional_int(payload.get("asserted_strength")),
            limitation_ids=_as_str_list(payload.get("limitation_ids")),
            rewrite=str(payload.get("rewrite") or ""),
            disposition=str(payload.get("disposition") or "open").strip(),
            source_step=_as_optional_int(payload.get("source_step")),
            note=str(payload.get("note") or ""),
        )

    def strength_is_valid(self) -> bool:
        return (self.asserted_strength is not None
                and MIN_CLAIM_STRENGTH <= int(self.asserted_strength)
                <= MAX_CLAIM_STRENGTH)

    def combined_text(self) -> str:
        return " ".join(part for part in (self.text, self.location.quote) if part)


@dataclass
class ClaimVerdict:
    """一条表述的判定结果（纯数据，供矩阵、CSV 与验收复算共用）。"""

    claim_id: str
    verdict: str = VERDICT_CLEARED
    asserted_strength: int | None = None
    supported_strength: int | None = None
    evidence_ids: list[str] = field(default_factory=list)
    reason_code: str = ""
    issue_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "verdict": self.verdict,
            "verdict_label": VERDICT_LABELS.get(self.verdict, ""),
            "asserted_strength": self.asserted_strength,
            "supported_strength": self.supported_strength,
            "gap": self.gap(),
            "evidence_ids": list(self.evidence_ids),
            "reason_code": self.reason_code,
            "issue_id": self.issue_id,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimVerdict":
        return cls(
            claim_id=str(payload.get("claim_id", "")).strip(),
            verdict=str(payload.get("verdict") or VERDICT_CLEARED),
            asserted_strength=_as_optional_int(payload.get("asserted_strength")),
            supported_strength=_as_optional_int(payload.get("supported_strength")),
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            reason_code=str(payload.get("reason_code") or ""),
            issue_id=str(payload.get("issue_id") or ""),
            detail=str(payload.get("detail") or ""),
        )

    def gap(self) -> int:
        """高报档位：主张强度减去支撑上限；无法比较时返回 0。"""
        if self.asserted_strength is None or self.supported_strength is None:
            return 0
        return max(0, int(self.asserted_strength) - int(self.supported_strength))

    def is_issue(self) -> bool:
        return self.verdict in (VERDICT_OVERSTATED, VERDICT_UNSUPPORTED)

    def issue_class(self) -> str:
        if self.verdict == VERDICT_OVERSTATED:
            return ISSUE_CLASS_OVERSTATED
        if self.verdict == VERDICT_UNSUPPORTED:
            return ISSUE_CLASS_UNSUPPORTED
        return ""


@dataclass
class FixSuggestion:
    """一条改法：动作 + 目标等级 + 指令 + 作者改写句（若有）。"""

    action: str = ""
    target_strength: int = 0
    directive: str = ""
    rewrite: str = ""
    gap_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "target_strength": int(self.target_strength),
            "target_code": (STRENGTH_CODES.get(int(self.target_strength), "")
                            if int(self.target_strength) > 0 else ""),
            "directive": self.directive,
            "rewrite": self.rewrite,
            "gap_note": self.gap_note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FixSuggestion":
        return cls(
            action=str(payload.get("action") or ""),
            target_strength=int(payload.get("target_strength", 0) or 0),
            directive=str(payload.get("directive") or ""),
            rewrite=str(payload.get("rewrite") or ""),
            gap_note=str(payload.get("gap_note") or ""),
        )


@dataclass
class IssueRecord:
    """一条红队意见：问题类别 + 位置 + 改法 + 处置状态（带链哈希）。"""

    issue_id: str
    claim_id: str
    issue_class: str = ISSUE_CLASS_OVERSTATED
    reason_code: str = ""
    severity: str = "medium"
    asserted_strength: int | None = None
    supported_strength: int | None = None
    gap: int = 0
    location: dict[str, Any] = field(default_factory=dict)
    fix: dict[str, Any] = field(default_factory=dict)
    evidence_ids: list[str] = field(default_factory=list)
    quote: str = ""
    claim_text: str = ""
    status: str = "open"
    detail: str = ""
    prev_hash: str = ""
    record_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "claim_id": self.claim_id,
            "issue_class": self.issue_class,
            "issue_class_label": ISSUE_CLASS_LABELS.get(self.issue_class, ""),
            "reason_code": self.reason_code,
            "severity": self.severity,
            "severity_label": SEVERITY_LABELS.get(self.severity, ""),
            "asserted_strength": self.asserted_strength,
            "supported_strength": self.supported_strength,
            "gap": int(self.gap),
            "location": dict(self.location),
            "fix": dict(self.fix),
            "evidence_ids": list(self.evidence_ids),
            "quote": self.quote,
            "claim_text": self.claim_text,
            "status": self.status,
            "detail": self.detail,
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IssueRecord":
        location = payload.get("location")
        fix = payload.get("fix")
        return cls(
            issue_id=str(payload.get("issue_id", "")).strip(),
            claim_id=str(payload.get("claim_id", "")).strip(),
            issue_class=str(payload.get("issue_class")
                            or ISSUE_CLASS_OVERSTATED),
            reason_code=str(payload.get("reason_code") or ""),
            severity=str(payload.get("severity") or "medium"),
            asserted_strength=_as_optional_int(payload.get("asserted_strength")),
            supported_strength=_as_optional_int(payload.get("supported_strength")),
            gap=int(payload.get("gap", 0) or 0),
            location=dict(location) if isinstance(location, Mapping) else {},
            fix=dict(fix) if isinstance(fix, Mapping) else {},
            evidence_ids=_as_str_list(payload.get("evidence_ids")),
            quote=str(payload.get("quote") or ""),
            claim_text=str(payload.get("claim_text") or ""),
            status=str(payload.get("status") or "open"),
            detail=str(payload.get("detail") or ""),
            prev_hash=str(payload.get("prev_hash") or ""),
            record_hash=str(payload.get("record_hash") or ""),
        )

    def anchor(self) -> LocationAnchor:
        return LocationAnchor.from_dict(self.location)

    def fix_model(self) -> FixSuggestion:
        return FixSuggestion.from_dict(self.fix)

    def has_location(self) -> bool:
        anchor = self.anchor()
        return bool(normalize_text(anchor.section)) and anchor.has_quote()

    def has_fix(self) -> bool:
        fix = self.fix_model()
        return bool(normalize_text(fix.directive)) and (
            fix.action == "downgrade" or fix.action == "add_evidence_or_drop")


@dataclass
class MatchCell:
    """强度匹配矩阵的一个格子：主张等级 × 支撑等级 的计数。"""

    asserted: int
    supported: int | None
    count: int = 0
    issue_count: int = 0
    claim_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "asserted": int(self.asserted),
            "asserted_code": STRENGTH_CODES.get(int(self.asserted), ""),
            "supported": self.supported,
            "supported_code": (STRENGTH_CODES.get(int(self.supported), "")
                               if self.supported is not None else "NONE"),
            "count": int(self.count),
            "issue_count": int(self.issue_count),
            "claim_ids": list(self.claim_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MatchCell":
        return cls(
            asserted=int(payload.get("asserted", 0) or 0),
            supported=_as_optional_int(payload.get("supported")),
            count=int(payload.get("count", 0) or 0),
            issue_count=int(payload.get("issue_count", 0) or 0),
            claim_ids=_as_str_list(payload.get("claim_ids")),
        )


@dataclass
class ReviewSummary:
    """红队审阅总账：每个数字都可从产物记录独立重算。"""

    claim_total: int = 0
    claim_cleared: int = 0
    claim_unsupported: int = 0
    claim_overstated: int = 0
    claim_invalid: int = 0
    issue_total: int = 0
    issue_unsupported: int = 0
    issue_overstated: int = 0
    issue_high: int = 0
    issue_medium: int = 0
    issue_low: int = 0
    match_rate: float = 0.0
    unsupported_rate: float = 0.0
    overstatement_rate: float = 0.0
    issue_ratio: float = 0.0
    location_complete: int = 0
    location_ratio: float = 0.0
    fix_complete: int = 0
    fix_ratio: float = 0.0
    mean_gap: float = 0.0
    max_gap: int = 0
    weighted_kappa: float = 0.0
    evidence_total: int = 0
    evidence_cited: int = 0
    evidence_orphan: int = 0
    orphan_ratio: float = 0.0
    citation_total: int = 0
    citation_density: float = 0.0
    matrix_cells: int = 0
    matrix_claims: int = 0
    weighted_severity: int = 0
    open_issue: int = 0
    revised_issue: int = 0
    rejected_issue: int = 0
    disposition_rate: float = 0.0
    meets_target: bool = False
    target_issue_ratio: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_total": int(self.claim_total),
            "claim_cleared": int(self.claim_cleared),
            "claim_unsupported": int(self.claim_unsupported),
            "claim_overstated": int(self.claim_overstated),
            "claim_invalid": int(self.claim_invalid),
            "issue_total": int(self.issue_total),
            "issue_unsupported": int(self.issue_unsupported),
            "issue_overstated": int(self.issue_overstated),
            "issue_high": int(self.issue_high),
            "issue_medium": int(self.issue_medium),
            "issue_low": int(self.issue_low),
            "match_rate": float(self.match_rate),
            "unsupported_rate": float(self.unsupported_rate),
            "overstatement_rate": float(self.overstatement_rate),
            "issue_ratio": float(self.issue_ratio),
            "location_complete": int(self.location_complete),
            "location_ratio": float(self.location_ratio),
            "fix_complete": int(self.fix_complete),
            "fix_ratio": float(self.fix_ratio),
            "mean_gap": float(self.mean_gap),
            "max_gap": int(self.max_gap),
            "weighted_kappa": float(self.weighted_kappa),
            "evidence_total": int(self.evidence_total),
            "evidence_cited": int(self.evidence_cited),
            "evidence_orphan": int(self.evidence_orphan),
            "orphan_ratio": float(self.orphan_ratio),
            "citation_total": int(self.citation_total),
            "citation_density": float(self.citation_density),
            "matrix_cells": int(self.matrix_cells),
            "matrix_claims": int(self.matrix_claims),
            "weighted_severity": int(self.weighted_severity),
            "open_issue": int(self.open_issue),
            "revised_issue": int(self.revised_issue),
            "rejected_issue": int(self.rejected_issue),
            "disposition_rate": float(self.disposition_rate),
            "meets_target": bool(self.meets_target),
            "target_issue_ratio": float(self.target_issue_ratio),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewSummary":
        return cls(
            claim_total=int(payload.get("claim_total", 0) or 0),
            claim_cleared=int(payload.get("claim_cleared", 0) or 0),
            claim_unsupported=int(payload.get("claim_unsupported", 0) or 0),
            claim_overstated=int(payload.get("claim_overstated", 0) or 0),
            claim_invalid=int(payload.get("claim_invalid", 0) or 0),
            issue_total=int(payload.get("issue_total", 0) or 0),
            issue_unsupported=int(payload.get("issue_unsupported", 0) or 0),
            issue_overstated=int(payload.get("issue_overstated", 0) or 0),
            issue_high=int(payload.get("issue_high", 0) or 0),
            issue_medium=int(payload.get("issue_medium", 0) or 0),
            issue_low=int(payload.get("issue_low", 0) or 0),
            match_rate=_as_float(payload.get("match_rate")),
            unsupported_rate=_as_float(payload.get("unsupported_rate")),
            overstatement_rate=_as_float(payload.get("overstatement_rate")),
            issue_ratio=_as_float(payload.get("issue_ratio")),
            location_complete=int(payload.get("location_complete", 0) or 0),
            location_ratio=_as_float(payload.get("location_ratio")),
            fix_complete=int(payload.get("fix_complete", 0) or 0),
            fix_ratio=_as_float(payload.get("fix_ratio")),
            mean_gap=_as_float(payload.get("mean_gap")),
            max_gap=int(payload.get("max_gap", 0) or 0),
            weighted_kappa=_as_float(payload.get("weighted_kappa")),
            evidence_total=int(payload.get("evidence_total", 0) or 0),
            evidence_cited=int(payload.get("evidence_cited", 0) or 0),
            evidence_orphan=int(payload.get("evidence_orphan", 0) or 0),
            orphan_ratio=_as_float(payload.get("orphan_ratio")),
            citation_total=int(payload.get("citation_total", 0) or 0),
            citation_density=_as_float(payload.get("citation_density")),
            matrix_cells=int(payload.get("matrix_cells", 0) or 0),
            matrix_claims=int(payload.get("matrix_claims", 0) or 0),
            weighted_severity=int(payload.get("weighted_severity", 0) or 0),
            open_issue=int(payload.get("open_issue", 0) or 0),
            revised_issue=int(payload.get("revised_issue", 0) or 0),
            rejected_issue=int(payload.get("rejected_issue", 0) or 0),
            disposition_rate=_as_float(payload.get("disposition_rate")),
            meets_target=bool(payload.get("meets_target", False)),
            target_issue_ratio=_as_float(
                payload.get("target_issue_ratio"), default=1.0),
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
class ReviewBundle:
    """一次红队审阅的完整结果（纯数据，无文件 IO）。"""

    config: dict[str, Any]
    evidence: list[SupportEvidence] = field(default_factory=list)
    claims: list[ClaimRecord] = field(default_factory=list)
    verdicts: list[ClaimVerdict] = field(default_factory=list)
    issues: list[IssueRecord] = field(default_factory=list)
    cells: list[MatchCell] = field(default_factory=list)
    summary: ReviewSummary = field(default_factory=ReviewSummary)
    violations: list[Violation] = field(default_factory=list)
    chain_check: dict[str, Any] = field(default_factory=dict)
    recompute_check: dict[str, Any] = field(default_factory=dict)
    linkage_check: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": dict(self.config),
            "evidence": [item.to_dict() for item in self.evidence],
            "claims": [item.to_dict() for item in self.claims],
            "verdicts": [item.to_dict() for item in self.verdicts],
            "issues": [item.to_dict() for item in self.issues],
            "cells": [item.to_dict() for item in self.cells],
            "summary": self.summary.to_dict(),
            "violations": [item.to_dict() for item in self.violations],
            "chain_check": dict(self.chain_check),
            "recompute_check": dict(self.recompute_check),
            "linkage_check": dict(self.linkage_check),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReviewBundle":
        return cls(
            config=dict(payload.get("config", {})),
            evidence=[SupportEvidence.from_dict(x)
                      for x in payload.get("evidence", [])
                      if isinstance(x, Mapping)],
            claims=[ClaimRecord.from_dict(x)
                    for x in payload.get("claims", [])
                    if isinstance(x, Mapping)],
            verdicts=[ClaimVerdict.from_dict(x)
                      for x in payload.get("verdicts", [])
                      if isinstance(x, Mapping)],
            issues=[IssueRecord.from_dict(x)
                    for x in payload.get("issues", [])
                    if isinstance(x, Mapping)],
            cells=[MatchCell.from_dict(x)
                   for x in payload.get("cells", [])
                   if isinstance(x, Mapping)],
            summary=ReviewSummary.from_dict(payload.get("summary", {})),
            violations=[Violation.from_dict(x)
                        for x in payload.get("violations", [])
                        if isinstance(x, Mapping)],
            chain_check=dict(payload.get("chain_check", {})),
            recompute_check=dict(payload.get("recompute_check", {})),
            linkage_check=dict(payload.get("linkage_check", {})),
            synthetic=bool(payload.get("synthetic", False)),
            notice=str(payload.get("notice", "")),
        )

    def blocking(self) -> list[Violation]:
        return [item for item in self.violations
                if item.severity == SEVERITY_BLOCKING]

    def warnings(self) -> list[Violation]:
        return [item for item in self.violations
                if item.severity == SEVERITY_WARNING]

    def issues_of_class(self, issue_class: str) -> list[IssueRecord]:
        return [item for item in self.issues
                if item.issue_class == issue_class]

    def verdict_of(self, claim_id: str) -> ClaimVerdict | None:
        target = normalize_token(claim_id)
        for item in self.verdicts:
            if normalize_token(item.claim_id) == target:
                return item
        return None


# ---------------------------------------------------------------------------
# 3. 文本、序列化与等级解析内核（全部本文件内联实现）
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


def text_length(text: Any) -> int:
    """去空白折叠后的字符数（中文按字计，用于引句/改写句长度门槛）。"""
    return len(normalize_text(text))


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


def fmt_number(value: float | None, *, digits: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not math.isfinite(value):
        return "—"
    return f"{value:.{digits}g}"


def parse_strength_level(raw: Any) -> int | None:
    """解析主张/支撑等级：接受整数、L#、等级名与约定别名。

    非法或越界返回 None，由调用方登记违规；不做"猜一个最近等级"的兜底。
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        if isinstance(raw, float) and not math.isfinite(raw):
            return None
        value = int(raw)
        if float(value) != float(raw):
            return None
        return value if MIN_SUPPORT_STRENGTH <= value <= MAX_SUPPORT_STRENGTH \
            else None
    text = normalize_text(raw).lower()
    if not text:
        return None
    if text in STRENGTH_ALIASES:
        return STRENGTH_ALIASES[text]
    if NUMERIC_TOKEN_RE.match(text):
        value = int(float(text))
        return value if MIN_SUPPORT_STRENGTH <= value <= MAX_SUPPORT_STRENGTH \
            else None
    return None


def strength_label(level: Any) -> str:
    """等级的人读标签；未知等级返回「未分级」，不冒充某一级。"""
    try:
        value = int(level)
    except (TypeError, ValueError):
        return "未分级"
    return STRENGTH_LABELS.get(value, "未分级")


def strength_code(level: Any) -> str:
    try:
        value = int(level)
    except (TypeError, ValueError):
        return "L?"
    return STRENGTH_CODES.get(value, "L?")


def strength_short(level: Any) -> str:
    try:
        value = int(level)
    except (TypeError, ValueError):
        return "未分级"
    return STRENGTH_SHORT.get(value, "未分级")


def absolute_markers_in(text: Any) -> list[str]:
    """返回文本中出现的绝对化措辞（去重、保持词表顺序）。"""
    body = normalize_text(text).lower()
    return [marker for marker in ABSOLUTE_MARKERS
            if marker.lower() in body]


def severity_weight(value: Any) -> int:
    """严重度权重查表；未知值返回 0（调用方应同时登记违规）。"""
    return int(SEVERITY_WEIGHTS.get(str(value), 0))


def disposition_label(value: Any) -> str:
    return DISPOSITION_LABELS.get(str(value), "未登记")


def build_config(raw_thresholds: Any) -> dict[str, Any]:
    """仅由输入阈值构造配置（纯函数，供自测直接调用）。"""
    config: dict[str, Any] = dict(DEFAULT_CONFIG)
    if isinstance(raw_thresholds, Mapping):
        for key in DEFAULT_CONFIG:
            if key in raw_thresholds and raw_thresholds[key] is not None:
                config[key] = raw_thresholds[key]
    for key in ("min_quote_chars", "high_gap", "min_rewrite_chars"):
        try:
            config[key] = int(config[key])
        except (TypeError, ValueError, OverflowError) as exc:
            raise RedTeamInputError(f"{key} 必须是整数") from exc
    if config["min_quote_chars"] < 1:
        raise RedTeamInputError("min_quote_chars 至少为 1")
    if config["min_rewrite_chars"] < 1:
        raise RedTeamInputError("min_rewrite_chars 至少为 1")
    if not (1 <= config["high_gap"] <= MAX_CLAIM_STRENGTH):
        raise RedTeamInputError(
            f"high_gap 必须位于 [1,{MAX_CLAIM_STRENGTH}]")
    config["require_rewrite"] = _as_bool(config["require_rewrite"])
    config["duplicate_claim_jaccard"] = _as_float(
        config["duplicate_claim_jaccard"])
    if not (0.0 < config["duplicate_claim_jaccard"] <= 1.0):
        raise RedTeamInputError(
            "duplicate_claim_jaccard 必须位于 (0,1]")
    return config


def effective_config(ctx: Any, raw_thresholds: Any) -> dict[str, Any]:
    """合并方法学参数：输入阈值 -> 框架 config_value 覆盖（后者优先）。"""
    config = build_config(raw_thresholds)
    overrides = {
        "min_quote_chars": ctx.config_value("redteam_min_quote_chars", None),
        "high_gap": ctx.config_value("redteam_high_gap", None),
        "require_rewrite": ctx.config_value("redteam_require_rewrite", None),
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
    config["min_quote_chars"] = int(config["min_quote_chars"])
    config["high_gap"] = int(config["high_gap"])
    config["require_rewrite"] = _as_bool(config["require_rewrite"])
    if config["min_quote_chars"] < 1:
        raise RedTeamInputError("min_quote_chars 至少为 1")
    if not (1 <= config["high_gap"] <= MAX_CLAIM_STRENGTH):
        raise RedTeamInputError(
            f"high_gap 必须位于 [1,{MAX_CLAIM_STRENGTH}]")
    return config


# ---------------------------------------------------------------------------
# 4. 输入解析：结构不合规立即抛领域异常，不做静默兜底
# ---------------------------------------------------------------------------


def _require_list(payload: Mapping[str, Any], key: str, *,
                  where: str) -> list[Mapping[str, Any]]:
    """取一个必填的对象列表；缺字段/类型不符立即抛输入异常。"""
    raw = payload.get(key)
    if raw is None:
        raise RedTeamInputError(f"{where} 缺字段 {key!r}")
    if not isinstance(raw, list):
        raise RedTeamInputError(f"{where} 的 {key} 必须是列表")
    rows: list[Mapping[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise RedTeamInputError(
                f"{where} 的 {key} 第 {index + 1} 条不是对象")
        rows.append(item)
    return rows


def _check_identifier(value: str, *, where: str) -> None:
    if not IDENT_PATTERN.match(str(value)):
        raise RedTeamInputError(f"{where} 编号非法：{value!r}")


def _check_unique(items: Sequence[Any], attr: str, *, where: str) -> None:
    """编号去重（按规范化形式比较），重复即输入不合规。"""
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        key = normalize_token(getattr(item, attr))
        if not key:
            raise RedTeamInputError(f"{where} 第 {index + 1} 条 {attr} 为空")
        if key in seen:
            raise RedTeamInputError(
                f"{where} 的 {attr} 重复：{getattr(item, attr)!r}")
        seen[key] = index


def parse_evidence(payload: Mapping[str, Any]) -> list[SupportEvidence]:
    rows = _require_list(payload, "evidence", where="078_input")
    evidence = [SupportEvidence.from_dict(row) for row in rows]
    for index, item in enumerate(evidence):
        _check_identifier(item.evidence_id, where=f"证据第 {index + 1} 条")
    _check_unique(evidence, "evidence_id", where="证据登记表")
    return evidence


def parse_claims(payload: Mapping[str, Any]) -> list[ClaimRecord]:
    rows = _require_list(payload, "claims", where="078_input")
    claims = [ClaimRecord.from_dict(row) for row in rows]
    for index, item in enumerate(claims):
        _check_identifier(item.claim_id, where=f"待审表述第 {index + 1} 条")
    _check_unique(claims, "claim_id", where="待审表述清单")
    return claims


def index_by(items: Iterable[Any], attr: str) -> dict[str, Any]:
    """按规范化编号建索引；调用前应已保证编号唯一。"""
    out: dict[str, Any] = {}
    for item in items:
        out[normalize_token(getattr(item, attr))] = item
    return out


def evidence_ceiling(claim: ClaimRecord,
                     evidence_index: Mapping[str, SupportEvidence]) -> int | None:
    """该表述所引证据中可支撑的最高等级；任一编号未登记则返回 None。"""
    if not claim.evidence_ids:
        return None
    ceilings: list[int] = []
    for evidence_id in claim.evidence_ids:
        item = evidence_index.get(normalize_token(evidence_id))
        if item is None:
            return None
        ceilings.append(int(item.max_strength)
                        if item.max_strength is not None else 0)
    return max(ceilings) if ceilings else None


# ---------------------------------------------------------------------------
# 5. 位置锚点校验与渲染
# ---------------------------------------------------------------------------


def check_location(claim: ClaimRecord,
                   config: Mapping[str, Any]) -> list[Violation]:
    """位置锚点必须可交付：章节非空、引句够长、字符区间与引句自洽。"""
    violations: list[Violation] = []
    anchor = claim.location
    subject = claim.claim_id
    min_quote = int(config.get("min_quote_chars", 6))
    if not normalize_text(anchor.section):
        violations.append(Violation(
            code=CODE_LOCATION_SECTION_MISSING,
            severity=SEVERITY_BLOCKING, subject_id=subject,
            detail=f"表述 {subject} 未给出章节位置，无法定位到稿件"))
    if not anchor.has_quote():
        violations.append(Violation(
            code=CODE_LOCATION_QUOTE_MISSING, severity=SEVERITY_BLOCKING,
            subject_id=subject,
            detail=f"表述 {subject} 未给出原文引句，无法核对上下文"))
    elif text_length(anchor.quote) < min_quote:
        violations.append(Violation(
            code=CODE_LOCATION_QUOTE_TOO_SHORT, severity=SEVERITY_BLOCKING,
            subject_id=subject,
            detail=(f"表述 {subject} 的引句仅 {text_length(anchor.quote)} 字，"
                    f"低于下限 {min_quote} 字")))
    if anchor.paragraph is not None and anchor.paragraph < 1:
        violations.append(Violation(
            code=CODE_LOCATION_PARAGRAPH_INVALID, severity=SEVERITY_BLOCKING,
            subject_id=subject,
            detail=f"表述 {subject} 的段号为 {anchor.paragraph}，必须 ≥1"))
    if anchor.has_span():
        start = int(anchor.char_start)
        end = int(anchor.char_end)
        quote_len = len(anchor.quote)
        if start < 0 or end <= start:
            violations.append(Violation(
                code=CODE_LOCATION_SPAN_MISMATCH,
                severity=SEVERITY_BLOCKING, subject_id=subject,
                detail=(f"表述 {subject} 的字符区间 [{start},{end}) 不合法")))
        elif end - start != quote_len:
            violations.append(Violation(
                code=CODE_LOCATION_SPAN_MISMATCH,
                severity=SEVERITY_BLOCKING, subject_id=subject,
                detail=(f"表述 {subject} 的字符区间跨度 {end - start} 与"
                        f"引句长度 {quote_len} 不一致")))
    elif anchor.char_start is not None or anchor.char_end is not None:
        violations.append(Violation(
            code=CODE_LOCATION_SPAN_INCOMPLETE, severity=SEVERITY_WARNING,
            subject_id=subject,
            detail=(f"表述 {subject} 只给出字符区间的一端，无法核对偏移；"
                    "章节与段落仍足以定位")))
    return violations


def location_completeness(claims: Sequence[ClaimRecord],
                          config: Mapping[str, Any]) -> tuple[int, int]:
    """返回（位置完整条数, 总数）；完整 = 章节 + 够长引句 + 区间自洽。"""
    total = len(claims)
    complete = 0
    for claim in claims:
        if not claim.location.is_complete(int(config.get("min_quote_chars", 6))):
            continue
        if claim.location.has_span():
            start = int(claim.location.char_start)
            end = int(claim.location.char_end)
            if start < 0 or end <= start \
                    or end - start != len(claim.location.quote):
                continue
        complete += 1
    return complete, total


# ---------------------------------------------------------------------------
# 6. 判定内核：三类判定 / 严重度 / 改法生成与校验
# ---------------------------------------------------------------------------


def classify_claim(claim: ClaimRecord,
                   evidence_index: Mapping[str, SupportEvidence]) -> ClaimVerdict:
    """把一条表述判成：证据不支持 / 表述过强 / 匹配（或强度非法）。

    判定只看「主张强度」与「所引证据可支撑上限」两个有序量，不读措辞，
    因此同一输入必然得到同一判定，可被独立重算。
    """
    if not claim.strength_is_valid():
        return ClaimVerdict(
            claim_id=claim.claim_id, verdict=VERDICT_INVALID,
            asserted_strength=claim.asserted_strength,
            supported_strength=None, evidence_ids=list(claim.evidence_ids),
            reason_code=CODE_CLAIM_STRENGTH_INVALID,
            detail=(f"主张强度 {claim.asserted_strength!r} 不在 "
                    f"L{MIN_CLAIM_STRENGTH}..L{MAX_CLAIM_STRENGTH} 范围内"))
    asserted = int(claim.asserted_strength)
    if not claim.evidence_ids:
        return ClaimVerdict(
            claim_id=claim.claim_id, verdict=VERDICT_UNSUPPORTED,
            asserted_strength=asserted, supported_strength=None,
            evidence_ids=[], reason_code=CODE_EVIDENCE_NO_CITATION,
            detail="该表述未引用任何证据编号，主张没有可核对的支撑来源")
    unknown = [eid for eid in claim.evidence_ids
               if normalize_token(eid) not in evidence_index]
    if unknown:
        hint = nearest_identifier(unknown[0],
                                  [item.evidence_id
                                   for item in evidence_index.values()])
        return ClaimVerdict(
            claim_id=claim.claim_id, verdict=VERDICT_UNSUPPORTED,
            asserted_strength=asserted, supported_strength=None,
            evidence_ids=list(claim.evidence_ids),
            reason_code=CODE_EVIDENCE_UNKNOWN,
            detail=(f"引用了证据库中不存在的编号 {unknown[0]!r}"
                    + (f"（疑似 {hint} 的编号笔误）" if hint else "")))
    ceiling = evidence_ceiling(claim, evidence_index)
    if ceiling is None:
        return ClaimVerdict(
            claim_id=claim.claim_id, verdict=VERDICT_UNSUPPORTED,
            asserted_strength=asserted, supported_strength=None,
            evidence_ids=list(claim.evidence_ids),
            reason_code=CODE_EVIDENCE_UNKNOWN,
            detail="所引证据的可支撑等级不可解析")
    if asserted > ceiling:
        return ClaimVerdict(
            claim_id=claim.claim_id, verdict=VERDICT_OVERSTATED,
            asserted_strength=asserted, supported_strength=ceiling,
            evidence_ids=list(claim.evidence_ids),
            reason_code=CODE_OVERSTATED,
            detail=(f"主张强度 L{asserted}（{strength_label(asserted)}）高于"
                    f"所引证据上限 L{ceiling}（{strength_label(ceiling)}），"
                    f"高报 {asserted - ceiling} 档"))
    return ClaimVerdict(
        claim_id=claim.claim_id, verdict=VERDICT_CLEARED,
        asserted_strength=asserted, supported_strength=ceiling,
        evidence_ids=list(claim.evidence_ids), reason_code="",
        detail=(f"主张强度 L{asserted}（{strength_label(asserted)}）不超过"
                f"所引证据上限 L{ceiling}（{strength_label(ceiling)}）"))


def severity_for_verdict(verdict: ClaimVerdict,
                         config: Mapping[str, Any]) -> str:
    """严重度：无支撑证据恒为高；高报达到 high_gap 为高，否则为中。"""
    if verdict.verdict == VERDICT_UNSUPPORTED:
        return "high"
    if verdict.verdict == VERDICT_OVERSTATED:
        return ("high" if verdict.gap() >= int(config.get("high_gap", 2))
                else "medium")
    return "low"


def build_fix(claim: ClaimRecord, verdict: ClaimVerdict,
              evidence_index: Mapping[str, SupportEvidence]) -> FixSuggestion:
    """按判定生成改法：过强给降级目标，不支持给补证据/删除指令。"""
    if verdict.verdict == VERDICT_OVERSTATED:
        target = int(verdict.supported_strength or 0)
        directive = (
            f"把该表述的主张强度从 L{verdict.asserted_strength} 降到 "
            f"L{target}（{strength_label(target)}）：所引证据"
            f"（{'、'.join(verdict.evidence_ids)}）最多支撑到 L{target}，"
            "保留该等级能支撑的措辞，删除超出部分。")
        return FixSuggestion(
            action=ACTION_DOWNGRADE, target_strength=target,
            directive=directive, rewrite=claim.rewrite,
            gap_note=f"高报 {verdict.gap()} 档")
    if verdict.verdict == VERDICT_UNSUPPORTED:
        if verdict.reason_code == CODE_EVIDENCE_NO_CITATION:
            directive = ("为该断言补充已登记的支撑证据编号；若补不出，"
                         "删除该断言或改为不含主张的描述句。")
        else:
            unknown = [eid for eid in verdict.evidence_ids
                       if normalize_token(eid) not in evidence_index]
            directive = (
                f"所引编号 {'、'.join(unknown) or '（空）'} 不在证据库中："
                "改为引用已登记的证据编号，或删除该断言；"
                "不得用未登记编号充当支撑。")
        return FixSuggestion(
            action=ACTION_ADD_EVIDENCE, target_strength=0,
            directive=directive, rewrite=claim.rewrite,
            gap_note="无可比较的支撑等级")
    return FixSuggestion(action="", target_strength=0, directive="",
                         rewrite=claim.rewrite, gap_note="")


def fix_is_complete(fix: FixSuggestion, claim: ClaimRecord,
                    config: Mapping[str, Any]) -> tuple[bool, str]:
    """改法可交付性：动作合法、目标等级低于主张、必要时给出改写句。"""
    if not normalize_text(fix.directive):
        return False, "改法缺少指令文本"
    if fix.action == ACTION_DOWNGRADE:
        target = int(fix.target_strength)
        if not (MIN_CLAIM_STRENGTH <= target <= MAX_CLAIM_STRENGTH):
            return False, f"降级目标 L{target} 越界"
        if claim.asserted_strength is None or target >= int(claim.asserted_strength):
            return False, "降级目标不低于原主张强度，无法构成降级"
    elif fix.action == ACTION_ADD_EVIDENCE:
        if int(fix.target_strength) != 0:
            return False, "补证据类改法不应给出降级目标等级"
    else:
        return False, f"改法动作 {fix.action!r} 不在允许集合内"
    if bool(config.get("require_rewrite")):
        need = int(config.get("min_rewrite_chars", 4))
        if text_length(fix.rewrite) < need:
            return False, f"配置要求改写句，但改写句仅 {text_length(fix.rewrite)} 字（下限 {need}）"
    return True, ""


def check_fixes(issues: Sequence[IssueRecord],
                claims_index: Mapping[str, ClaimRecord],
                config: Mapping[str, Any]) -> list[Violation]:
    """逐条核对改法；不合格即阻断，避免出现只判不修的意见。"""
    violations: list[Violation] = []
    for issue in issues:
        claim = claims_index.get(normalize_token(issue.claim_id))
        if claim is None:
            violations.append(Violation(
                code=CODE_FIX_MISSING, severity=SEVERITY_BLOCKING,
                subject_id=issue.issue_id,
                detail=f"意见 {issue.issue_id} 的表述 {issue.claim_id} 不在清单内"))
            continue
        ok, reason = fix_is_complete(issue.fix_model(), claim, config)
        if not ok:
            code = (CODE_FIX_TARGET_INVALID
                    if "目标" in reason else CODE_FIX_MISSING)
            violations.append(Violation(
                code=code, severity=SEVERITY_BLOCKING,
                subject_id=issue.issue_id,
                detail=f"意见 {issue.issue_id} 的改法不可交付：{reason}"))
    return violations


# ---------------------------------------------------------------------------
# 7. 结构违规检查：编号 / 文本 / 强度 / 处置状态 / 重复 / 绝对化措辞
# ---------------------------------------------------------------------------


def check_claim_records(claims: Sequence[ClaimRecord],
                        config: Mapping[str, Any]) -> list[Violation]:
    violations: list[Violation] = []
    if not claims:
        violations.append(Violation(
            code=CODE_NO_CLAIMS, severity=SEVERITY_BLOCKING,
            subject_id="claims", detail="待审表述清单为空，无从挑过度推断"))
        return violations
    threshold = float(config.get("duplicate_claim_jaccard", 0.92))
    min_text = 4
    for claim in claims:
        subject = claim.claim_id
        if text_length(claim.text) < min_text:
            violations.append(Violation(
                code=CODE_CLAIM_TEXT_EMPTY, severity=SEVERITY_BLOCKING,
                subject_id=subject,
                detail=(f"表述 {subject} 的正文字数 {text_length(claim.text)}"
                        f" 低于下限 {min_text}")))
        if claim.disposition not in DISPOSITIONS:
            violations.append(Violation(
                code=CODE_DISPOSITION_INVALID, severity=SEVERITY_WARNING,
                subject_id=subject,
                detail=(f"表述 {subject} 的处置状态 {claim.disposition!r} "
                        f"不在 {list(DISPOSITIONS)} 内")))
        if claim.disposition == "rejected" and not normalize_text(claim.note):
            violations.append(Violation(
                code=CODE_REJECTION_WITHOUT_REASON, severity=SEVERITY_WARNING,
                subject_id=subject,
                detail=(f"表述 {subject} 的意见被标为已驳回，但未记录驳回理由")))
    for index, current in enumerate(claims):
        for prior in claims[:index]:
            similarity = jaccard(current.text, prior.text)
            if similarity >= threshold:
                violations.append(Violation(
                    code=CODE_CLAIM_DUPLICATE, severity=SEVERITY_WARNING,
                    subject_id=current.claim_id,
                    detail=(f"表述 {current.claim_id} 与 {prior.claim_id} 的"
                            f"正文相似度 {similarity:.3f}，疑似重复录入")))
    return violations


def check_evidence_records(evidence: Sequence[SupportEvidence]) \
        -> list[Violation]:
    violations: list[Violation] = []
    if not evidence:
        violations.append(Violation(
            code=CODE_NO_EVIDENCE, severity=SEVERITY_BLOCKING,
            subject_id="evidence",
            detail="证据库为空，任何主张都无法核对支撑上限"))
        return violations
    for item in evidence:
        if not item.strength_is_valid():
            violations.append(Violation(
                code=CODE_EVIDENCE_STRENGTH_INVALID,
                severity=SEVERITY_BLOCKING, subject_id=item.evidence_id,
                detail=(f"证据 {item.evidence_id} 的可支撑等级 "
                        f"{item.max_strength!r} 不在 "
                        f"{MIN_SUPPORT_STRENGTH}..{MAX_SUPPORT_STRENGTH} 内")))
    return violations


def check_evidence_orphans(evidence: Sequence[SupportEvidence],
                           claims: Sequence[ClaimRecord]) -> list[Violation]:
    """登记了却从未被引用的证据只登记为提醒，供作者确认是否漏引。"""
    cited = {normalize_token(eid) for claim in claims
             for eid in claim.evidence_ids}
    violations: list[Violation] = []
    for item in evidence:
        if normalize_token(item.evidence_id) not in cited:
            violations.append(Violation(
                code=CODE_EVIDENCE_ORPHAN, severity=SEVERITY_WARNING,
                subject_id=item.evidence_id,
                detail=(f"证据 {item.evidence_id} 未被任何表述引用，"
                        "需确认是漏引还是多余登记")))
    return violations


def check_absolute_wording(claims: Sequence[ClaimRecord],
                           verdicts: Sequence[ClaimVerdict]) \
        -> list[Violation]:
    """支撑上限不高的表述若使用绝对化措辞，登记为提醒级措辞风险。"""
    verdict_index = {normalize_token(item.claim_id): item
                     for item in verdicts}
    violations: list[Violation] = []
    for claim in claims:
        verdict = verdict_index.get(normalize_token(claim.claim_id))
        if verdict is None or verdict.verdict == VERDICT_INVALID:
            continue
        ceiling = verdict.supported_strength
        if ceiling is None or int(ceiling) > STRENGTH_ASSOCIATIONAL:
            continue
        markers = absolute_markers_in(claim.text)
        if not markers:
            continue
        violations.append(Violation(
            code=CODE_ABSOLUTE_WORDING, severity=SEVERITY_WARNING,
            subject_id=claim.claim_id,
            detail=(f"表述 {claim.claim_id} 的支撑上限为 L{ceiling}，"
                    f"但正文出现绝对化措辞 {'、'.join(markers[:3])}")))
    return violations


def check_limitation_links(claims: Sequence[ClaimRecord],
                           known_ids: Sequence[str] | None) \
        -> tuple[list[Violation], dict[str, Any]]:
    """与上游 077 局限编号的交叉核对；上游不可用时如实标记为未核对。"""
    referenced: list[str] = []
    unknown: list[str] = []
    for claim in claims:
        for limitation_id in claim.limitation_ids:
            referenced.append(limitation_id)
            if known_ids is not None \
                    and normalize_token(limitation_id) \
                    not in {normalize_token(x) for x in known_ids}:
                unknown.append(limitation_id)
    violations: list[Violation] = []
    if known_ids is not None:
        for limitation_id in sorted(set(unknown)):
            hint = nearest_identifier(limitation_id, list(known_ids))
            violations.append(Violation(
                code=CODE_LIMITATION_LINK_UNKNOWN, severity=SEVERITY_WARNING,
                subject_id=limitation_id,
                detail=(f"表述引用的局限编号 {limitation_id!r} 不在上游"
                        " 077 局限清单中"
                        + (f"（疑似 {hint}）" if hint else ""))))
    return violations, {
        "checked": known_ids is not None,
        "known_limitation_count": len(list(known_ids or [])),
        "referenced_count": len(referenced),
        "distinct_referenced": len(set(referenced)),
        "unknown": sorted(set(unknown)),
        "note": ("上游 077 局限清单可用，已交叉核对引用编号"
                 if known_ids is not None else
                 "上游 077 局限清单不可用，引用编号未做交叉核对"),
    }


def sort_violations(violations: Sequence[Violation]) -> list[Violation]:
    return sorted(violations,
                  key=lambda v: (VIOLATION_RANK.get(v.severity, 9),
                                 v.code, v.subject_id, v.detail))


# ---------------------------------------------------------------------------
# 8. 强度匹配矩阵、加权 kappa 与总账
# ---------------------------------------------------------------------------


def matrix_cell_key(asserted: int, supported: int | None) -> tuple[int, int | None]:
    return (int(asserted), None if supported is None else int(supported))


def compute_matrix(verdicts: Sequence[ClaimVerdict]) -> list[MatchCell]:
    """按 4 个主张等级 × (0..4 + 无支撑) 建矩阵；非法强度不进矩阵。"""
    buckets: dict[tuple[int, int | None], list[ClaimVerdict]] = {}
    for asserted in CLAIM_STRENGTHS:
        for supported in SUPPORT_STRENGTHS:
            buckets[(asserted, supported)] = []
        buckets[(asserted, None)] = []
    for verdict in verdicts:
        if verdict.verdict == VERDICT_INVALID:
            continue
        if verdict.asserted_strength is None:
            continue
        key = matrix_cell_key(int(verdict.asserted_strength),
                              verdict.supported_strength)
        if key not in buckets:
            buckets[key] = []
        buckets[key].append(verdict)
    cells: list[MatchCell] = []
    for asserted in CLAIM_STRENGTHS:
        for supported in list(SUPPORT_STRENGTHS) + [None]:
            items = buckets.get((asserted, supported), [])
            cells.append(MatchCell(
                asserted=asserted, supported=supported,
                count=len(items),
                issue_count=sum(1 for item in items if item.is_issue()),
                claim_ids=[item.claim_id for item in items],
            ))
    return cells


def matrix_supported_columns() -> list[int | None]:
    """矩阵列顺序：0..4，最后一列为「无支撑」。"""
    return list(SUPPORT_STRENGTHS) + [None]


def quadratic_weighted_kappa(pairs: Sequence[tuple[int, int]]) -> float:
    """二次加权 kappa：度量主张强度与支撑上限的系统性偏移。

    等级域 0..4（含 0 = 不支撑），权重 = (i-j)^2 / (K-1)^2。
    完全一致返回 1.0；系统性抬高返回负值；无数据返回 0.0。
    """
    graded = [(int(a), int(b)) for a, b in pairs]
    if not graded:
        return 0.0
    size = MAX_SUPPORT_STRENGTH + 1
    observed = [[0 for _ in range(size)] for _ in range(size)]
    for asserted, supported in graded:
        if not (0 <= asserted < size and 0 <= supported < size):
            continue
        observed[asserted][supported] += 1
    total = sum(sum(row) for row in observed)
    if total == 0:
        return 0.0
    denominator = float((size - 1) ** 2)

    def weight(i: int, j: int) -> float:
        return ((i - j) ** 2) / denominator

    observed_agree = sum(weight(i, j) * observed[i][j]
                         for i in range(size) for j in range(size)) / total
    row_totals = [sum(observed[i]) for i in range(size)]
    col_totals = [sum(observed[i][j] for i in range(size))
                  for j in range(size)]
    expected_agree = sum(weight(i, j) * row_totals[i] * col_totals[j]
                         for i in range(size) for j in range(size)) \
        / float(total * total)
    if expected_agree <= 0.0:
        return 1.0 if observed_agree <= 0.0 else 0.0
    return 1.0 - observed_agree / expected_agree


def kappa_pairs(verdicts: Sequence[ClaimVerdict]) -> list[tuple[int, int]]:
    """仅取可比较的判定（主张等级与支撑等级都已知）做 kappa。"""
    pairs: list[tuple[int, int]] = []
    for verdict in verdicts:
        if verdict.verdict == VERDICT_INVALID:
            continue
        if verdict.asserted_strength is None:
            continue
        if verdict.supported_strength is None:
            continue
        pairs.append((int(verdict.asserted_strength),
                      int(verdict.supported_strength)))
    return pairs


def compute_summary(claims: Sequence[ClaimRecord],
                    verdicts: Sequence[ClaimVerdict],
                    issues: Sequence[IssueRecord],
                    evidence: Sequence[SupportEvidence],
                    cells: Sequence[MatchCell],
                    config: Mapping[str, Any]) -> ReviewSummary:
    """总账：判定构成、问题构成、位置/改法完整率、高报档位与证据使用。"""
    cleared = sum(1 for v in verdicts if v.verdict == VERDICT_CLEARED)
    unsupported = sum(1 for v in verdicts
                      if v.verdict == VERDICT_UNSUPPORTED)
    overstated = sum(1 for v in verdicts if v.verdict == VERDICT_OVERSTATED)
    invalid = sum(1 for v in verdicts if v.verdict == VERDICT_INVALID)
    total = len(verdicts)
    issue_unsupported = sum(1 for item in issues
                            if item.issue_class == ISSUE_CLASS_UNSUPPORTED)
    issue_overstated = sum(1 for item in issues
                           if item.issue_class == ISSUE_CLASS_OVERSTATED)
    location_complete, _ = location_completeness(claims, config)
    claims_index = {normalize_token(item.claim_id): item for item in claims}
    fix_complete = sum(
        1 for issue in issues
        if normalize_token(issue.claim_id) in claims_index
        and fix_is_complete(issue.fix_model(),
                            claims_index[normalize_token(issue.claim_id)],
                            config)[0])
    gaps = [v.gap() for v in verdicts
            if v.verdict == VERDICT_OVERSTATED]
    cited = {normalize_token(eid) for claim in claims
             for eid in claim.evidence_ids}
    evidence_cited = sum(1 for item in evidence
                         if normalize_token(item.evidence_id) in cited)
    citation_total = sum(len(claim.evidence_ids) for claim in claims)
    matrix_claims = sum(cell.count for cell in cells)
    weighted_severity = sum(severity_weight(item.severity) for item in issues)
    disposition_counts = {key: 0 for key in DISPOSITIONS}
    for issue in issues:
        if issue.status in disposition_counts:
            disposition_counts[issue.status] += 1
    handled = disposition_counts["revised"] + disposition_counts["rejected"]
    return ReviewSummary(
        claim_total=total,
        claim_cleared=cleared,
        claim_unsupported=unsupported,
        claim_overstated=overstated,
        claim_invalid=invalid,
        issue_total=len(issues),
        issue_unsupported=issue_unsupported,
        issue_overstated=issue_overstated,
        issue_high=sum(1 for item in issues if item.severity == "high"),
        issue_medium=sum(1 for item in issues if item.severity == "medium"),
        issue_low=sum(1 for item in issues if item.severity == "low"),
        match_rate=safe_ratio(cleared, total),
        unsupported_rate=safe_ratio(unsupported, total),
        overstatement_rate=safe_ratio(overstated, total),
        issue_ratio=safe_ratio(len(issues), total),
        location_complete=location_complete,
        location_ratio=safe_ratio(location_complete, len(claims)),
        fix_complete=fix_complete,
        fix_ratio=safe_ratio(fix_complete, len(issues)),
        mean_gap=(sum(gaps) / float(len(gaps))) if gaps else 0.0,
        max_gap=(max(gaps) if gaps else 0),
        weighted_kappa=quadratic_weighted_kappa(kappa_pairs(verdicts)),
        evidence_total=len(evidence),
        evidence_cited=evidence_cited,
        evidence_orphan=len(evidence) - evidence_cited,
        orphan_ratio=safe_ratio(len(evidence) - evidence_cited,
                                len(evidence)),
        citation_total=citation_total,
        citation_density=safe_ratio(citation_total, len(claims)),
        matrix_cells=len(cells),
        matrix_claims=matrix_claims,
        weighted_severity=weighted_severity,
        open_issue=disposition_counts["open"],
        revised_issue=disposition_counts["revised"],
        rejected_issue=disposition_counts["rejected"],
        disposition_rate=safe_ratio(handled, len(issues)),
        meets_target=matrix_claims == total - invalid,
        target_issue_ratio=1.0,
    )


def cell_by_key(cells: Sequence[MatchCell], asserted: int,
                supported: int | None) -> MatchCell | None:
    for cell in cells:
        if cell.asserted == int(asserted) and cell.supported == supported:
            return cell
    return None


def issues_sorted(issues: Sequence[IssueRecord]) -> list[IssueRecord]:
    """意见排序：问题类别优先（证据不支持在前），再按严重度与编号。"""
    return sorted(
        issues,
        key=lambda item: (ISSUE_CLASS_ORDER.get(item.issue_class, 9),
                          SEVERITY_RANK.get(item.severity, 9),
                          item.claim_id, item.issue_id))


# ---------------------------------------------------------------------------
# 9. 意见记录构造、哈希链、完整分析与独立重算
# ---------------------------------------------------------------------------

ACTION_DOWNGRADE = "downgrade"
ACTION_ADD_EVIDENCE = "add_evidence_or_drop"

# 参与哈希的扁平字段（固定顺序，扁平存储便于 JSONL/CSV 对照）。
HASH_FIELDS = (
    "claim_id", "issue_class", "reason_code", "severity",
    "asserted_strength", "supported_strength", "gap",
    "section", "paragraph", "quote", "char_start", "char_end",
    "evidence_ids", "action", "target_strength", "directive", "rewrite",
    "status", "detail", "claim_text",
)


def issue_flat(issue: IssueRecord) -> dict[str, Any]:
    """把意见压成扁平记录：JSONL 的存储形态与哈希的输入形态。"""
    anchor = issue.anchor()
    fix = issue.fix_model()
    return {
        "issue_id": issue.issue_id,
        "claim_id": issue.claim_id,
        "issue_class": issue.issue_class,
        "reason_code": issue.reason_code,
        "severity": issue.severity,
        "asserted_strength": issue.asserted_strength,
        "supported_strength": issue.supported_strength,
        "gap": int(issue.gap),
        "section": anchor.section,
        "paragraph": anchor.paragraph,
        "quote": anchor.quote,
        "char_start": anchor.char_start,
        "char_end": anchor.char_end,
        "evidence_ids": "|".join(issue.evidence_ids),
        "action": fix.action,
        "target_strength": int(fix.target_strength),
        "directive": fix.directive,
        "rewrite": fix.rewrite,
        "status": issue.status,
        "detail": issue.detail,
        "claim_text": issue.claim_text,
        "prev_hash": issue.prev_hash,
        "record_hash": issue.record_hash,
    }


def issue_from_flat(row: Mapping[str, Any]) -> IssueRecord:
    """从扁平记录还原意见对象；引句与字符区间原样取回。"""
    anchor = LocationAnchor(
        section=str(row.get("section") or ""),
        paragraph=_as_optional_int(row.get("paragraph")),
        quote=str(row.get("quote") or ""),
        char_start=_as_optional_int(row.get("char_start")),
        char_end=_as_optional_int(row.get("char_end")),
    )
    fix = FixSuggestion(
        action=str(row.get("action") or ""),
        target_strength=int(row.get("target_strength", 0) or 0),
        directive=str(row.get("directive") or ""),
        rewrite=str(row.get("rewrite") or ""),
        gap_note=(f"高报 {int(row.get('gap', 0) or 0)} 档"
                  if str(row.get("action") or "") == ACTION_DOWNGRADE
                  else "无可比较的支撑等级"
                  if str(row.get("action") or "") == ACTION_ADD_EVIDENCE
                  else ""),
    )
    return IssueRecord(
        issue_id=str(row.get("issue_id", "")).strip(),
        claim_id=str(row.get("claim_id", "")).strip(),
        issue_class=str(row.get("issue_class") or ISSUE_CLASS_OVERSTATED),
        reason_code=str(row.get("reason_code") or ""),
        severity=str(row.get("severity") or "medium"),
        asserted_strength=_as_optional_int(row.get("asserted_strength")),
        supported_strength=_as_optional_int(row.get("supported_strength")),
        gap=int(row.get("gap", 0) or 0),
        location=anchor.to_dict(),
        fix=fix.to_dict(),
        evidence_ids=_as_str_list(str(row.get("evidence_ids") or "").split("|")),
        quote=anchor.quote,
        claim_text=str(row.get("claim_text") or ""),
        status=str(row.get("status") or "open"),
        detail=str(row.get("detail") or ""),
        prev_hash=str(row.get("prev_hash") or ""),
        record_hash=str(row.get("record_hash") or ""),
    )


def hash_payload_from_flat(row: Mapping[str, Any]) -> dict[str, Any]:
    """哈希输入：只取固定字段，避免渲染标签变化导致链校验误报。"""
    payload: dict[str, Any] = {}
    for key in HASH_FIELDS:
        payload[key] = row.get(key, "")
    return payload


def build_issues(claims: Sequence[ClaimRecord],
                 verdicts: Sequence[ClaimVerdict],
                 evidence_index: Mapping[str, SupportEvidence],
                 config: Mapping[str, Any]) -> list[IssueRecord]:
    """只把两类问题转成意见（匹配的表述不进意见清单），并回填意见编号。"""
    verdict_index = {normalize_token(item.claim_id): item for item in verdicts}
    issues: list[IssueRecord] = []
    counter = 0
    for claim in claims:
        verdict = verdict_index.get(normalize_token(claim.claim_id))
        if verdict is None or not verdict.is_issue():
            continue
        counter += 1
        issue_id = f"RT-{counter:03d}"
        fix = build_fix(claim, verdict, evidence_index)
        issue = IssueRecord(
            issue_id=issue_id,
            claim_id=claim.claim_id,
            issue_class=verdict.issue_class(),
            reason_code=verdict.reason_code,
            severity=severity_for_verdict(verdict, config),
            asserted_strength=verdict.asserted_strength,
            supported_strength=verdict.supported_strength,
            gap=verdict.gap(),
            location=claim.location.to_dict(),
            fix=fix.to_dict(),
            evidence_ids=list(verdict.evidence_ids),
            quote=claim.location.quote,
            claim_text=claim.text,
            status=(claim.disposition if claim.disposition in DISPOSITIONS
                    else "open"),
            detail=verdict.detail,
        )
        verdict.issue_id = issue_id
        issues.append(issue)
    return issues


def chain_genesis(config: Mapping[str, Any],
                  claims: Sequence[ClaimRecord],
                  evidence: Sequence[SupportEvidence]) -> str:
    """链的起点：由输入内容与配置共同决定，换输入必换链头。"""
    return sha256_obj(round_floats({
        "step": STEP_NUM,
        "config": dict(config),
        "claims": [item.to_dict() for item in claims],
        "evidence": [item.to_dict() for item in evidence],
    }))


def assign_issue_chain(issues: Sequence[IssueRecord], genesis: str) -> str:
    """按意见编号顺序串链；返回链头（最后一条的记录哈希）。"""
    prev = genesis
    for issue in sorted(issues, key=lambda item: item.issue_id):
        row = issue_flat(issue)
        digest = sha256_obj({"prev_hash": prev,
                             "issue": hash_payload_from_flat(row)})
        issue.prev_hash = prev
        issue.record_hash = digest
        prev = digest
    return prev


def verify_issue_chain(rows: Sequence[Mapping[str, Any]], genesis: str) \
        -> dict[str, Any]:
    """从产物行重算整条链，逐条核对前驱哈希与记录哈希。"""
    ordered = sorted(rows, key=lambda item: str(item.get("issue_id", "")))
    mismatches: list[str] = []
    prev = genesis
    for index, row in enumerate(ordered, 1):
        if str(row.get("prev_hash", "")) != prev:
            mismatches.append(
                f"第 {index} 条（{row.get('issue_id', '')}）前驱哈希不连续")
        expected = sha256_obj({"prev_hash": prev,
                               "issue": hash_payload_from_flat(row)})
        if str(row.get("record_hash", "")) != expected:
            mismatches.append(
                f"第 {index} 条（{row.get('issue_id', '')}）记录哈希不可复算")
        prev = str(row.get("record_hash", ""))
    return {
        "ok": not mismatches and bool(rows),
        "length": len(ordered),
        "genesis": genesis,
        "head": prev,
        "mismatches": mismatches,
    }


def analyze_redteam(payload: Mapping[str, Any], *,
                    config: Mapping[str, Any] | None = None,
                    raise_on_blocking: bool = True,
                    with_recompute: bool = True,
                    known_limitation_ids: Sequence[str] | None = None) \
        -> ReviewBundle:
    """纯函数：同一输入两次调用产出完全一致，不含文件 IO 与网络。"""
    if not isinstance(payload, Mapping):
        raise RedTeamInputError("078_input 顶层必须是对象")
    cfg = dict(config) if config is not None else build_config(
        payload.get("thresholds", {}))
    evidence = parse_evidence(payload)
    claims = parse_claims(payload)
    evidence_index = index_by(evidence, "evidence_id")
    claims_index = index_by(claims, "claim_id")

    verdicts: list[ClaimVerdict] = []
    for claim in claims:
        verdicts.append(classify_claim(claim, evidence_index))

    issues = build_issues(claims, verdicts, evidence_index, cfg)
    cells = compute_matrix(verdicts)
    summary = compute_summary(claims, verdicts, issues, evidence, cells, cfg)

    violations: list[Violation] = []
    violations.extend(check_claim_records(claims, cfg))
    violations.extend(check_evidence_records(evidence))
    for claim in claims:
        violations.extend(check_location(claim, cfg))
    for verdict in verdicts:
        # 判定为「表述过强 / 证据不支持」是红队审阅的正常产出，不是交付缺陷：
        # 它们进入意见清单与矩阵计数，不当作阻断项。只有输入材料本身违法
        # （强度等级非法）才阻断，因为此时无法给出可比较的判定。
        if verdict.verdict == VERDICT_INVALID:
            violations.append(Violation(
                code=CODE_CLAIM_STRENGTH_INVALID, severity=SEVERITY_BLOCKING,
                subject_id=verdict.claim_id, detail=verdict.detail))
    violations.extend(check_fixes(issues, claims_index, cfg))
    violations.extend(check_evidence_orphans(evidence, claims))
    violations.extend(check_absolute_wording(claims, verdicts))
    link_violations, linkage = check_limitation_links(claims,
                                                      known_limitation_ids)
    violations.extend(link_violations)
    if summary.matrix_claims != summary.claim_total - summary.claim_invalid:
        violations.append(Violation(
            code="MATRIX_CELL_SUM_MISMATCH", severity=SEVERITY_BLOCKING,
            subject_id="matrix",
            detail=(f"矩阵计数 {summary.matrix_claims} 与可判定表述 "
                    f"{summary.claim_total - summary.claim_invalid} 不一致")))
    violations = sort_violations(violations)

    genesis = chain_genesis(cfg, claims, evidence)
    chain_head = assign_issue_chain(issues, genesis)

    blocking = [item for item in violations
                if item.severity == SEVERITY_BLOCKING]
    if blocking and raise_on_blocking:
        codes = sorted({item.code for item in blocking})
        raise ReviewStructureError(
            "红队意见清单存在阻断级缺陷：" + ", ".join(codes)
            + f"（共 {len(blocking)} 条）", blocking)

    bundle = ReviewBundle(
        config=cfg,
        evidence=evidence,
        claims=claims,
        verdicts=verdicts,
        issues=issues,
        cells=cells,
        summary=summary,
        violations=violations,
        chain_check={
            "ok": True,
            "length": len(issues),
            "genesis": genesis,
            "head": chain_head,
        },
        linkage_check=dict(linkage),
        synthetic=bool(payload.get("synthetic", False)),
        notice=str(payload.get("notice", "")),
    )
    bundle.recompute_check = (
        recompute_bundle(payload, cfg, bundle, known_limitation_ids)
        if with_recompute else
        {"ok": True, "skipped": True,
         "checked_claims": len(claims),
         "checked_issues": len(issues),
         "mismatches": []})
    return bundle


def recompute_bundle(payload: Mapping[str, Any],
                     config: Mapping[str, Any],
                     reference: ReviewBundle,
                     known_limitation_ids: Sequence[str] | None = None) \
        -> dict[str, Any]:
    """独立第二遍：重跑完整分析，逐项比对判定、矩阵、总账、链头与违规。"""
    fresh = analyze_redteam(payload, config=config,
                            raise_on_blocking=False,
                            with_recompute=False,
                            known_limitation_ids=known_limitation_ids)
    mismatches: list[str] = []
    if len(fresh.claims) != len(reference.claims):
        mismatches.append("待审表述条数不一致")
    if len(fresh.verdicts) != len(reference.verdicts):
        mismatches.append("判定条数不一致")
    elif [item.to_dict() for item in fresh.verdicts] \
            != [item.to_dict() for item in reference.verdicts]:
        mismatches.append("逐条判定与重算不一致")
    if [item.to_dict() for item in fresh.cells] \
            != [item.to_dict() for item in reference.cells]:
        mismatches.append("强度匹配矩阵与重算不一致")
    if round_floats(fresh.summary.to_dict()) \
            != round_floats(reference.summary.to_dict()):
        mismatches.append("统计总账与重算不一致")
    left_issues = [hash_payload_from_flat(issue_flat(item))
                   for item in sorted(reference.issues,
                                      key=lambda x: x.issue_id)]
    right_issues = [hash_payload_from_flat(issue_flat(item))
                    for item in sorted(fresh.issues,
                                       key=lambda x: x.issue_id)]
    if left_issues != right_issues:
        mismatches.append("意见清单内容与重算不一致")
    if reference.chain_check.get("head") != fresh.chain_check.get("head"):
        mismatches.append("意见链链头与重算不一致")
    if [item.to_dict() for item in reference.violations] \
            != [item.to_dict() for item in fresh.violations]:
        mismatches.append("违规清单与重算不一致")
    if reference.linkage_check != fresh.linkage_check:
        mismatches.append("上游局限交叉核对结果与重算不一致")
    return {
        "ok": not mismatches,
        "checked_claims": len(fresh.claims),
        "checked_issues": len(fresh.issues),
        "checked_cells": len(fresh.cells),
        "mismatches": mismatches,
        "recomputed_head": fresh.chain_check.get("head", ""),
    }


def run_detector_probes(payload: Mapping[str, Any],
                        config: Mapping[str, Any]) -> dict[str, Any]:
    """五个故意破坏的副本，证明判定器确实会触发而不是恒返回放行。"""
    probes: list[dict[str, Any]] = []

    def add(name: str, expected_code: str,
            mutate: Callable[[dict[str, Any]], None],
            override: Mapping[str, Any] | None = None) -> None:
        candidate = copy.deepcopy(dict(payload))
        probe_config = dict(config)
        if override:
            probe_config.update(dict(override))
        try:
            mutate(candidate)
        except (KeyError, IndexError, TypeError) as exc:
            probes.append({"probe": name, "expected_code": expected_code,
                           "fired": False, "codes": [],
                           "error": f"{type(exc).__name__}: {exc}"})
            return
        probe_bundle = analyze_redteam(candidate, config=probe_config,
                                       raise_on_blocking=False,
                                       with_recompute=False)
        blocking_codes = sorted({item.code for item in probe_bundle.blocking()})
        warning_codes = sorted({item.code for item in probe_bundle.warnings()})
        reason_codes = sorted({item.reason_code for item in probe_bundle.issues
                               if item.reason_code})
        observed = sorted(set(blocking_codes) | set(warning_codes)
                          | set(reason_codes))
        probes.append({
            "probe": name,
            "expected_code": expected_code,
            "fired": expected_code in observed,
            "codes": observed,
            "blocking_codes": blocking_codes,
            "issue_reason_codes": reason_codes,
            "blocking_count": len(probe_bundle.blocking()),
            "issue_count": len(probe_bundle.issues),
        })

    reference = analyze_redteam(payload, config=config,
                                raise_on_blocking=False,
                                with_recompute=False)
    verdict_index = {normalize_token(item.claim_id): item
                     for item in reference.verdicts}

    def pick_cleared(ceiling_lt: int | None = None) -> str:
        for verdict in reference.verdicts:
            if verdict.verdict != VERDICT_CLEARED:
                continue
            if ceiling_lt is not None and (
                    verdict.supported_strength is None
                    or int(verdict.supported_strength) >= ceiling_lt):
                continue
            return verdict.claim_id
        raise KeyError("没有符合条件的已放行表述可破坏")

    def drop_citation(candidate: dict[str, Any]) -> None:
        target = pick_cleared()
        for row in candidate["claims"]:
            if row.get("claim_id") == target:
                row["evidence_ids"] = []
                return
        raise KeyError(f"待审清单中找不到 {target}")

    def raise_strength(candidate: dict[str, Any]) -> None:
        target = pick_cleared(ceiling_lt=MAX_CLAIM_STRENGTH)
        for row in candidate["claims"]:
            if row.get("claim_id") == target:
                row["asserted_strength"] = MAX_CLAIM_STRENGTH
                return
        raise KeyError(f"待审清单中找不到 {target}")

    def erase_location(candidate: dict[str, Any]) -> None:
        targets = [item.claim_id for item in reference.issues]
        if not targets:
            raise KeyError("没有意见可供抹掉位置")
        target = targets[0]
        for row in candidate["claims"]:
            if row.get("claim_id") == target:
                row["location"] = {"section": "", "paragraph": None,
                                   "quote": "", "char_start": None,
                                   "char_end": None}
                return
        raise KeyError(f"待审清单中找不到 {target}")

    def drop_rewrite(candidate: dict[str, Any]) -> None:
        targets = [item.claim_id for item in reference.issues]
        if not targets:
            raise KeyError("没有意见可供抹掉改写句")
        for row in candidate["claims"]:
            if row.get("claim_id") in targets:
                row["rewrite"] = ""
                return
        raise KeyError("待审清单中找不到带意见的表述")

    def forge_evidence(candidate: dict[str, Any]) -> None:
        first = candidate["claims"][0]
        first["evidence_ids"] = ["E-FORGED-404"]

    add("drop_citation", CODE_EVIDENCE_NO_CITATION, drop_citation)
    add("raise_strength", CODE_OVERSTATED, raise_strength)
    add("erase_location", CODE_LOCATION_SECTION_MISSING, erase_location)
    add("drop_rewrite", CODE_FIX_MISSING, drop_rewrite,
        override={"require_rewrite": True})
    add("forge_evidence", CODE_EVIDENCE_UNKNOWN, forge_evidence)
    return {
        "probe_count": len(probes),
        "fired_count": sum(1 for item in probes if item["fired"]),
        "all_fired": all(item["fired"] for item in probes),
        "probes": probes,
    }


def summarize_violation_codes(bundle: ReviewBundle) -> dict[str, int]:
    counts: dict[str, int] = {}
    for violation in bundle.violations:
        counts[violation.code] = counts.get(violation.code, 0) + 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------------------
# 10. 输入装载与可选上游
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 078_input.json；缺输入直接抛 EvidenceError 阻塞，不兜底造假。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise RedTeamInputError("078_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise RedTeamInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise RedTeamInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    config = effective_config(ctx, payload.get("thresholds", {}))
    return dict(payload), config


def summarize_upstream(view: Any) -> dict[str, Any]:
    """读取上游产物的形态信息（文件数/键数/首行），不复制其结论。"""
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


def read_upstream_limitation_ids(ctx: Any) -> tuple[list[str] | None, dict[str, Any]]:
    """从 077 的覆盖矩阵读取局限编号清单；不可用时如实返回 None。"""
    view = ctx.upstream(77, optional=True)
    if view is None:
        return None, {"available": False,
                      "reason": "upstream_077_artifact_missing",
                      "artifact": ""}
    path = _Path(view.path)
    matrix = path.parent / "077_coverage_matrix.json"
    if not matrix.is_file():
        return None, {"available": False,
                      "reason": "upstream_077_matrix_missing",
                      "artifact": path.name}
    try:
        data = json.loads(matrix.read_text(encoding=io.ENCODING))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None, {"available": False,
                      "reason": "upstream_077_matrix_unreadable",
                      "artifact": matrix.name}
    rows = data.get("limitations") if isinstance(data, Mapping) else None
    if not isinstance(rows, list):
        return None, {"available": False,
                      "reason": "upstream_077_limitations_missing",
                      "artifact": matrix.name}
    ids = [str(row.get("limitation_id", "")).strip()
           for row in rows if isinstance(row, Mapping)
           and str(row.get("limitation_id", "")).strip()]
    return (ids, {"available": True, "reason": "upstream_077_matrix_present",
                  "artifact": matrix.name, "count": len(ids)})


def collect_upstream_refs(ctx: Any, payload: Mapping[str, Any]) \
        -> dict[str, Any]:
    """对可选上游 076/077 逐条登记可用性；缺失如实记因，不算失败。"""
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
                            "reason": "target_not_integer", "shape": "",
                            "files": 0, "sha256": ""})
            continue
        if num >= STEP_NUM or num < 1:
            records.append({"step": num, "available": False,
                            "reason": "future_or_self_step_cannot_be_upstream",
                            "shape": "", "files": 0, "sha256": ""})
            continue
        view = ctx.upstream(num, optional=True)
        if view is None:
            records.append({"step": num, "available": False,
                            "reason": "upstream_artifact_missing",
                            "shape": "", "files": 0, "sha256": ""})
            continue
        origin = next((item for item in ctx.data_origins
                       if item.get("name") == f"upstream_{num:03d}"), None)
        info = summarize_upstream(view)
        records.append({
            "step": num, "available": True,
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


# ---------------------------------------------------------------------------
# 11. 主产物渲染：八个固定章节全部由数据驱动
# ---------------------------------------------------------------------------


def render_overview_section(bundle: ReviewBundle) -> list[str]:
    """第一节：判定口径 + 总账（数字全部来自本次计算）。"""
    summary = bundle.summary
    lines = [
        io.markdown_table(
            ["统计项", "取值"],
            [["待审表述条数", summary.claim_total],
             ["匹配（放行）", summary.claim_cleared],
             ["证据不支持", summary.claim_unsupported],
             ["表述过强", summary.claim_overstated],
             ["强度等级非法", summary.claim_invalid],
             ["意见条数", summary.issue_total],
             ["其中证据不支持", summary.issue_unsupported],
             ["其中表述过强", summary.issue_overstated],
             ["高严重度", summary.issue_high],
             ["中严重度", summary.issue_medium],
             ["低严重度", summary.issue_low],
             ["匹配率", f"{summary.match_rate:.3f}"],
             ["证据不支持率", f"{summary.unsupported_rate:.3f}"],
             ["表述过强率", f"{summary.overstatement_rate:.3f}"],
             ["意见密度（条/表述）", f"{summary.issue_ratio:.3f}"],
             ["位置完整率", f"{summary.location_ratio:.3f}"],
             ["改法完整率", f"{summary.fix_ratio:.3f}"],
             ["平均高报档位", f"{summary.mean_gap:.3f}"],
             ["最大高报档位", summary.max_gap],
             ["二次加权 kappa", f"{summary.weighted_kappa:.4f}"],
             ["登记证据数", summary.evidence_total],
             ["被引用证据数", summary.evidence_cited],
             ["未被引用证据数", summary.evidence_orphan],
             ["证据引用总数", summary.citation_total],
             ["引用密度（条/表述）", f"{summary.citation_density:.3f}"],
             ["严重度加权和", summary.weighted_severity],
             ["待处理意见", summary.open_issue],
             ["已修订意见", summary.revised_issue],
             ["已驳回意见", summary.rejected_issue]]),
        "",
        "判定口径（程序只做强度匹配，不改写论文句子）：",
        "",
        "- 主张强度分四级：L1 描述、L2 关联、L3 比较、L4 因果或外推；"
        "等级越高，要求的证据支撑越强。",
        "- 每条证据登记一个「最多能支撑到哪一级」的上限；上限 0 表示该证据"
        "已登记但不能支撑任何强度主张。",
        "- **证据不支持**：该表述未引用任何证据编号，或引用的编号不在证据库里。",
        "- **表述过强**：证据存在且已登记，但主张强度高于证据上限；"
        "高报档位 = 主张强度 − 支撑上限。",
        "- 匹配：主张强度不高于支撑上限，放行；放行不等于该结论成立，"
        "只说明这句话没有超出它引用的证据。",
        "- 严重度：无支撑证据恒为高；高报达到 "
        f"{bundle.config.get('high_gap')} 档为高，否则为中。",
        "- 二次加权 kappa 为负表示主张强度系统性高于支撑上限；"
        "它只是整体偏移的度量，不替代逐条意见。",
        "",
    ]
    return lines


def render_matrix_section(bundle: ReviewBundle) -> list[str]:
    """第二节：4×6 强度匹配矩阵 + 问题格清单。"""
    columns: list[int | None] = matrix_supported_columns()
    header = ["主张强度 \\ 支撑上限"]
    header.extend([f"L{s}" if s is not None else "无支撑" for s in columns])
    rows: list[list[Any]] = []
    for asserted in CLAIM_STRENGTHS:
        row: list[Any] = [f"L{asserted}（{strength_label(asserted)}）"]
        for supported in columns:
            cell = cell_by_key(bundle.cells, asserted, supported)
            row.append(cell.count if cell else 0)
        rows.append(row)
    issue_rows: list[list[Any]] = []
    for cell in bundle.cells:
        if cell.issue_count == 0:
            continue
        issue_rows.append([
            f"L{cell.asserted}（{strength_label(cell.asserted)}）",
            (f"L{cell.supported}" if cell.supported is not None else "无支撑"),
            cell.count,
            cell.issue_count,
            "、".join(cell.claim_ids),
        ])
    lines = [
        (f"矩阵覆盖 {bundle.summary.matrix_claims} 条可判定表述，"
         f"共 {len(bundle.cells)} 个格子（4 个主张等级 × 6 个支撑列）；"
         f"强度等级非法的 {bundle.summary.claim_invalid} 条不进矩阵。"),
        "",
        io.markdown_table(header, rows),
        "问题格（计数 > 0 且落在主张强度高于支撑上限的格子或「无支撑」列）：",
        "",
        io.markdown_table(
            ["主张强度", "支撑上限", "格内条数", "其中问题条数", "表述编号"],
            issue_rows or [["—", "—", 0, 0, "无问题格"]]),
        "",
        io.markdown_table(
            ["整体偏移指标", "取值"],
            [["二次加权 kappa", f"{bundle.summary.weighted_kappa:.4f}"],
             ["平均高报档位", f"{bundle.summary.mean_gap:.3f}"],
             ["最大高报档位", bundle.summary.max_gap],
             ["可比较表述数", len(kappa_pairs(bundle.verdicts))],
             ["证据不支持条数", bundle.summary.issue_unsupported],
             ["表述过强条数", bundle.summary.issue_overstated]]),
        "",
    ]
    return lines


def render_issue_class_section(bundle: ReviewBundle, issue_class: str,
                               section_no: int) -> list[str]:
    """第三、四节：两类问题各自成章，计数与矩阵口径一致。"""
    label = ISSUE_CLASS_LABELS[issue_class]
    subset = issues_sorted(bundle.issues_of_class(issue_class))
    lines = [
        (f"本类意见 {len(subset)} 条（占全部意见 "
         f"{safe_ratio(len(subset), len(bundle.issues)):.3f}）。"
         + ("这类问题指表述没有可核对的支撑来源。"
            if issue_class == ISSUE_CLASS_UNSUPPORTED
            else "这类问题指证据存在，但主张强度超过证据上限。")),
        "",
    ]
    if not subset:
        lines.extend([f"本次没有判定为「{label}」的表述。", ""])
        return lines
    rows: list[list[Any]] = []
    for issue in subset:
        anchor = issue.anchor()
        fix = issue.fix_model()
        rows.append([
            issue.issue_id,
            issue.claim_id,
            SEVERITY_LABELS.get(issue.severity, issue.severity),
            (f"L{issue.asserted_strength}"
             if issue.asserted_strength is not None else "—"),
            (f"L{issue.supported_strength}"
             if issue.supported_strength is not None else "无支撑"),
            issue.gap if issue.issue_class == ISSUE_CLASS_OVERSTATED else "—",
            f"§{anchor.section} · 第 {anchor.paragraph} 段"
            if anchor.paragraph is not None else f"§{anchor.section or '缺章节'}",
            display_text(anchor.quote)[:28] or "缺引句",
            (f"降到 L{fix.target_strength}"
             if fix.action == ACTION_DOWNGRADE else "补证据或删除"),
        ])
    lines.append(io.markdown_table(
        ["意见", "表述", "严重度", "主张强度", "支撑上限", "高报档位",
         "位置", "引句", "改法动作"], rows))
    lines.append("")
    lines.append("逐条原因（由判定结果直接渲染，不含额外推断）：")
    lines.append("")
    for index, issue in enumerate(subset, 1):
        lines.append(f"{section_no}.{index} {issue.issue_id} · "
                     f"{issue.claim_id}：{display_text(issue.detail)}")
        lines.append("")
    return lines


def render_issue_detail_section(bundle: ReviewBundle) -> list[str]:
    """第五节：每条意见的位置、强度对比、改法与处置状态。"""
    ordered = issues_sorted(bundle.issues)
    lines = [
        (f"本节逐条列出 {len(ordered)} 条意见。每条都带位置锚点与改法指令；"
         "改法指令由判定结果生成，作者改写句若已录入则一并给出。"),
        "",
    ]
    if not ordered:
        lines.extend(["本次没有产生任何意见。", ""])
        return lines
    for index, issue in enumerate(ordered, 1):
        anchor = issue.anchor()
        fix = issue.fix_model()
        lines.append(f"### 5.{index} {issue.issue_id} · {issue.claim_id} · "
                     f"{ISSUE_CLASS_LABELS.get(issue.issue_class, '')} · "
                     f"严重度{SEVERITY_LABELS.get(issue.severity, '未分级')}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "取值"],
            [["问题类别", f"{issue.issue_class}"
              f"（{ISSUE_CLASS_LABELS.get(issue.issue_class, '')}）"],
             ["触发代码", issue.reason_code],
             ["位置", anchor.render()],
             ["原文引句", display_text(anchor.quote) or "缺引句"],
             ["原句", display_text(issue.claim_text)],
             ["主张强度", f"L{issue.asserted_strength}"
              f"（{strength_label(issue.asserted_strength)}）"
              if issue.asserted_strength is not None else "未分级"],
             ["证据上限", f"L{issue.supported_strength}"
              f"（{strength_label(issue.supported_strength)}）"
              if issue.supported_strength is not None else "无可比较上限"],
             ["高报档位", issue.gap],
             ["引用证据", "、".join(issue.evidence_ids) or "（未引用）"],
             ["改法动作", fix.action or "（缺）"],
             ["改法目标", (f"L{fix.target_strength}"
                           if fix.action == ACTION_DOWNGRADE else "—")],
             ["处置状态", f"{issue.status}"
              f"（{disposition_label(issue.status)}）"]]))
        lines.append("")
        lines.append(f"改法指令：{display_text(fix.directive) or '（缺改法指令）'}")
        lines.append("")
        if fix.rewrite:
            lines.append(f"作者改写句：{display_text(fix.rewrite)}")
            lines.append("")
        lines.append(f"判定依据：{display_text(issue.detail)}")
        lines.append("")
    return lines


def render_cleared_section(bundle: ReviewBundle) -> list[str]:
    """第六节：放行表述及其强度对照（便于作者自查口径）。"""
    cleared = [item for item in bundle.verdicts
               if item.verdict == VERDICT_CLEARED]
    lines = [
        (f"放行 {len(cleared)} 条表述：主张强度不超过所引证据上限。"
         "放行只表示强度匹配，不代表结论已被证实。"),
        "",
    ]
    if not cleared:
        lines.extend(["本次没有放行表述。", ""])
        return lines
    claim_index = {normalize_token(item.claim_id): item for item in bundle.claims}
    rows: list[list[Any]] = []
    for verdict in cleared:
        claim = claim_index.get(normalize_token(verdict.claim_id))
        rows.append([
            verdict.claim_id,
            f"L{verdict.asserted_strength}",
            f"L{verdict.supported_strength}",
            "、".join(verdict.evidence_ids) or "—",
            (claim.location.render() if claim else "—"),
            display_text(claim.text)[:40] if claim else "—",
        ])
    lines.append(io.markdown_table(
        ["表述", "主张强度", "支撑上限", "引用证据", "位置", "正文"],
        rows))
    lines.append("")
    return lines


def render_evidence_section(bundle: ReviewBundle) -> list[str]:
    """第七节：证据登记、被引用次数与未引用证据。"""
    cited_count: dict[str, int] = {}
    for claim in bundle.claims:
        for evidence_id in claim.evidence_ids:
            key = normalize_token(evidence_id)
            cited_count[key] = cited_count.get(key, 0) + 1
    rows: list[list[Any]] = []
    for item in bundle.evidence:
        key = normalize_token(item.evidence_id)
        hits = cited_count.get(key, 0)
        rows.append([
            item.evidence_id,
            item.source_step if item.source_step is not None else "—",
            item.kind or "—",
            item.locator or "—",
            f"L{item.max_strength}" if item.max_strength is not None else "未给",
            strength_label(item.max_strength)
            if item.max_strength is not None else "未分级",
            hits,
            "已引用" if hits else "未引用",
        ])
    orphan = [item for item in bundle.evidence
              if cited_count.get(normalize_token(item.evidence_id), 0) == 0]
    lines = [
        (f"证据库登记 {len(bundle.evidence)} 条，其中 {len(orphan)} 条"
         "未被任何表述引用；引用总次数 "
         f"{bundle.summary.citation_total}。"),
        "",
        io.markdown_table(
            ["证据", "来源步骤", "类型", "定位符", "支撑上限", "等级含义",
             "被引用次数", "状态"], rows),
        "",
    ]
    if orphan:
        lines.append("未引用证据（提醒级，需作者确认是漏引还是多余登记）：")
        lines.append("")
        for item in orphan:
            lines.append(f"- {item.evidence_id}：{display_text(item.description)}")
        lines.append("")
    return lines


def render_governance_section(bundle: ReviewBundle,
                              upstream: Mapping[str, Any],
                              ctx: Any) -> list[str]:
    """第八节：链校验、独立重算、上游交叉核对、数据血缘与口径声明。"""
    chain = bundle.chain_check
    recompute = bundle.recompute_check
    linkage = bundle.linkage_check
    lines = [
        io.markdown_table(
            ["复核项", "结果"],
            [["意见链长度", chain.get("length", 0)],
             ["意见链链头", chain.get("head", "")],
             ["意见链校验", "一致" if chain.get("ok") else "不一致"],
             ["独立重算表述数", recompute.get("checked_claims", 0)],
             ["独立重算意见数", recompute.get("checked_issues", 0)],
             ["独立重算矩阵格数", recompute.get("checked_cells", 0)],
             ["独立重算一致性", "一致" if recompute.get("ok") else "不一致"],
             ["重算差异项",
              "、".join(recompute.get("mismatches", [])) or "无"],
             ["上游局限交叉核对", "已核对" if linkage.get("checked")
              else "未核对"],
             ["引用的局限编号数", linkage.get("distinct_referenced", 0)],
             ["未知局限编号数", len(linkage.get("unknown", []))],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
        "上游产物登记（076/077 全部按可选读取；缺失不影响本步执行）：",
        "",
    ]
    rows: list[list[Any]] = []
    for record in upstream.get("records", []):
        rows.append([
            record.get("step"),
            "是" if record.get("available") else "否",
            record.get("reason", ""),
            str(record.get("shape", ""))[:60] or "—",
            (str(record.get("sha256", ""))[:16] + "…")
            if record.get("sha256") else "—",
        ])
    lines.append(io.markdown_table(
        ["步骤", "可用", "原因", "形态", "SHA-256(前16位)"],
        rows or [["—", "—", "无目标", "—", "—"]]))
    lines.append("")
    origin_rows = [[item.get("name", ""), item.get("origin", ""),
                    item.get("path", ""),
                    (item.get("sha256", "")[:16] + "…")
                    if item.get("sha256") else "—"]
                   for item in getattr(ctx, "data_origins", [])]
    lines.append(io.markdown_table(
        ["输入", "来源", "路径", "SHA-256(前16位)"],
        origin_rows or [["—", "无", "—", "—"]]))
    lines.extend([
        "",
        "- 本清单只做主张强度与证据上限的匹配判定，不改写论文句子，"
        "也不判断研究结论本身是否成立。",
        "- 位置与改法是每条意见的交付要件：位置缺失或改法缺失都会阻断本步，"
        "避免出现无法执行的审阅意见。",
        "- 「证据不支持」与「表述过强」分章分计数：前者是缺少可核对来源，"
        "后者是来源存在但被超出使用，两者的修法不同。",
        "- 意见处置状态由人工推进；程序只记录 open / revised / rejected，"
        "不代替作者关闭意见。",
        "- 自检模式使用明确标注 SYNTHETIC 的材料，其产物不是科研证据。",
        "",
    ])
    return lines


def render_document_md(bundle: ReviewBundle,
                       upstream: Mapping[str, Any],
                       ctx: Any) -> str:
    """主产物：红队意见清单，八个固定章节全部由数据渲染。"""
    spec = spec_of(STEP_NUM)
    lines: list[str] = [
        f"# 步骤 {STEP_NUM:03d} · {SLUG} · 红队意见清单（过度推断）",
        "",
        "> 本清单由程序依据「待审表述清单」与「证据可支撑上限」逐条比对生成；"
        "所有问题定位与改法都来自可复算的强度匹配结果，程序不代写研究结论、"
        "也不替作者改写句子。",
        "",
        io.markdown_table(
            ["字段", "值"],
            [["职责", spec.duty], ["输入", spec.inputs],
             ["输出", spec.outputs], ["主产物", spec.artifact_rel],
             ["验收标准", "每条过度推断有位置与改法；"
              "区分「证据不支持」与「表述过强」"],
             ["数据来源", "SYNTHETIC_SELFTEST" if bundle.synthetic
              else "RESEARCHER_INPUT"]]),
        "",
    ]
    sections: list[tuple[str, list[str]]] = [
        (DOC_SECTIONS[0], render_overview_section(bundle)),
        (DOC_SECTIONS[1], render_matrix_section(bundle)),
        (DOC_SECTIONS[2], render_issue_class_section(
            bundle, ISSUE_CLASS_UNSUPPORTED, 3)),
        (DOC_SECTIONS[3], render_issue_class_section(
            bundle, ISSUE_CLASS_OVERSTATED, 4)),
        (DOC_SECTIONS[4], render_issue_detail_section(bundle)),
        (DOC_SECTIONS[5], render_cleared_section(bundle)),
        (DOC_SECTIONS[6], render_evidence_section(bundle)),
        (DOC_SECTIONS[7], render_governance_section(bundle, upstream, ctx)),
    ]
    for index, (title, body) in enumerate(sections, 1):
        lines.append(f"## {index}. {title}")
        lines.append("")
        lines.extend(body)
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# 12. 结构化产物渲染
# ---------------------------------------------------------------------------


def render_matrix_payload(bundle: ReviewBundle,
                          upstream: Mapping[str, Any],
                          ctx: Any) -> dict[str, Any]:
    """强度匹配矩阵 JSON：矩阵 + 判定 + 意见 + 总账 + 违规 + 核验。"""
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
        "strength_scale": {
            "levels": list(CLAIM_STRENGTHS),
            "labels": {str(level): STRENGTH_LABELS[level]
                       for level in CLAIM_STRENGTHS},
            "support_levels": list(SUPPORT_STRENGTHS),
            "support_note": "支撑上限 0 表示已登记但不能支撑任何强度主张",
        },
        "cells": [cell.to_dict() for cell in bundle.cells],
        "supported_columns": [("NONE" if item is None else item)
                              for item in matrix_supported_columns()],
        "claims": [item.to_dict() for item in bundle.claims],
        "evidence": [item.to_dict() for item in bundle.evidence],
        "verdicts": [item.to_dict() for item in bundle.verdicts],
        "issues": [item.to_dict() for item in bundle.issues],
        "summary": bundle.summary.to_dict(),
        "violations": [item.to_dict() for item in bundle.violations],
        "violation_summary": summarize_violation_codes(bundle),
        "blocking_codes": sorted({item.code for item in bundle.blocking()}),
        "chain_check": dict(bundle.chain_check),
        "recompute_check": dict(bundle.recompute_check),
        "linkage_check": dict(bundle.linkage_check),
        "upstream_cross_references": dict(upstream),
        "data_origins": list(getattr(ctx, "data_origins", [])),
        "section_titles": list(DOC_SECTIONS),
        "issue_classes": list(ISSUE_CLASSES),
    }


def render_claim_rows(bundle: ReviewBundle) -> list[dict[str, Any]]:
    """判定明细：一行一条表述，字段与 CSV 表头一致。"""
    claim_index = {normalize_token(item.claim_id): item
                   for item in bundle.claims}
    high_gap = int(bundle.config.get("high_gap", 2))
    rows: list[dict[str, Any]] = []
    for verdict in bundle.verdicts:
        claim = claim_index.get(normalize_token(verdict.claim_id))
        if verdict.verdict == VERDICT_UNSUPPORTED:
            severity = "high"
        elif verdict.verdict == VERDICT_OVERSTATED:
            severity = "high" if verdict.gap() >= high_gap else "medium"
        else:
            severity = ""
        rows.append({
            "claim_id": verdict.claim_id,
            "verdict": verdict.verdict,
            "asserted_strength": verdict.asserted_strength
            if verdict.asserted_strength is not None else "",
            "supported_strength": verdict.supported_strength
            if verdict.supported_strength is not None else "",
            "gap": verdict.gap(),
            "issue_id": verdict.issue_id,
            "issue_class": verdict.issue_class(),
            "severity": severity,
            "evidence_ids": "|".join(verdict.evidence_ids),
            "location": claim.location.render() if claim else "",
        })
    return rows


def render_issue_rows(bundle: ReviewBundle) -> list[dict[str, Any]]:
    """逐条意见 JSONL：扁平字段 + 链哈希，便于逐行核对。"""
    return [issue_flat(item)
            for item in sorted(bundle.issues, key=lambda x: x.issue_id)]


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) \
        -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": sum(1 for case in cases if case["passed"]),
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(bundle: ReviewBundle,
                                upstream: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]],
                                probes: Mapping[str, Any],
                                violation_summary: Mapping[str, int],
                                limitation_source: Mapping[str, Any]) \
        -> dict[str, Any]:
    blocking = bundle.blocking()
    return {
        "step": STEP_NUM,
        "generated_at": io.utc_now_iso(),
        "blocking_count": len(blocking),
        "warning_count": len(bundle.warnings()),
        "blocking_codes": sorted({item.code for item in blocking}),
        "violation_summary": dict(violation_summary),
        "summary": bundle.summary.to_dict(),
        "cells": [cell.to_dict() for cell in bundle.cells],
        "chain_check": dict(bundle.chain_check),
        "recompute_check": dict(bundle.recompute_check),
        "linkage_check": dict(bundle.linkage_check),
        "limitation_source": dict(limitation_source),
        "detector_probes": dict(probes),
        "upstream_cross_references": dict(upstream),
        "self_test": {
            "total": len(cases),
            "passed": sum(1 for case in cases if case["passed"]),
        },
        "acceptance_statement": (
            "每条被判定为过度推断的表述都带位置锚点与改法指令；"
            "「证据不支持」与「表述过强」分章分计数，均可从产物独立复算。"),
    }


# ---------------------------------------------------------------------------
# 13. 自测辅助：确定性用例记录、异常断言与合成材料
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
                  expected: Sequence[str],
                  known_limitation_ids: Sequence[str] | None = None) -> bool:
    """对一份输入运行非阻断分析，核对阻断代码集合是否包含期望项。"""
    try:
        bundle = analyze_redteam(payload, config=config,
                                 raise_on_blocking=False,
                                 known_limitation_ids=known_limitation_ids)
    except RedTeamInputError:
        return False
    codes = {item.code for item in bundle.blocking()}
    return all(code in codes for code in expected)


def _anchor(section: str, paragraph: int, quote: str,
            start: int | None = None) -> dict[str, Any]:
    """构造位置锚点；给了起点就按引句长度算出终点，保证区间自洽。"""
    payload: dict[str, Any] = {
        "section": section,
        "paragraph": int(paragraph),
        "quote": quote,
        "char_start": None,
        "char_end": None,
    }
    if start is not None:
        payload["char_start"] = int(start)
        payload["char_end"] = int(start) + len(quote)
    return payload


def _self_test_material() -> dict[str, Any]:
    """自测专用合成材料：结构真实、文本与编号均为合成，不写入科研产物。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "thresholds": {
            "min_quote_chars": 6,
            "high_gap": 2,
            "require_rewrite": False,
            "min_rewrite_chars": 4,
            "duplicate_claim_jaccard": 0.92,
        },
        "evidence": [
            {"evidence_id": "SE1", "source_step": 76,
             "locator": "table:syn-76-01/row:02", "kind": "descriptive",
             "max_strength": 3, "description": "合成描述记录一"},
            {"evidence_id": "SE2", "source_step": 76,
             "locator": "table:syn-76-01/row:05", "kind": "association",
             "max_strength": 3, "description": "合成关联记录一"},
            {"evidence_id": "SE3", "source_step": 76,
             "locator": "table:syn-76-02/row:01", "kind": "comparison",
             "max_strength": 2, "description": "合成比较记录一"},
            {"evidence_id": "SE4", "source_step": 76,
             "locator": "table:syn-76-02/row:03", "kind": "comparison",
             "max_strength": 2, "description": "合成比较记录二"},
            {"evidence_id": "SE5", "source_step": 77,
             "locator": "table:syn-77-01/row:02", "kind": "annotation",
             "max_strength": 2, "description": "合成标注记录一"},
            {"evidence_id": "SE6", "source_step": 77,
             "locator": "table:syn-77-01/row:04", "kind": "causal_probe",
             "max_strength": 4, "description": "合成机制记录一"},
            {"evidence_id": "SE7", "source_step": 77,
             "locator": "section:syn-77-02", "kind": "robustness",
             "max_strength": 3, "description": "合成稳健性记录一"},
            {"evidence_id": "SE8", "source_step": 77,
             "locator": "table:syn-77-03/row:01", "kind": "sensitivity",
             "max_strength": 1, "description": "合成敏感性记录一"},
            {"evidence_id": "SE9", "source_step": 76,
             "locator": "section:syn-76-04", "kind": "descriptive",
             "max_strength": 0, "description": "合成记录一，故意不被引用"},
        ],
        "claims": [
            {"claim_id": "SC01",
             "text": "合成表述一：合成分组的取值分布可用以描述合成记录。",
             "location": _anchor("结果", 1, "合成分组的取值分布"),
             "evidence_ids": ["SE1"], "asserted_strength": 1,
             "limitation_ids": [], "rewrite": "", "disposition": "open",
             "source_step": 76},
            {"claim_id": "SC02",
             "text": "合成表述二：合成分组与合成标记之间存在关联。",
             "location": _anchor("结果", 2, "合成分组与合成标记存在关联",
                                 start=120),
             "evidence_ids": ["SE2"], "asserted_strength": 2,
             "limitation_ids": [], "rewrite": "", "disposition": "open",
             "source_step": 76},
            {"claim_id": "SC03",
             "text": "合成表述三：合成干预导致合成结局发生变化。",
             "location": _anchor("讨论", 1, "合成干预导致合成结局变化"),
             "evidence_ids": ["SE3"], "asserted_strength": 4,
             "limitation_ids": ["SL7"],
             "rewrite": "合成干预与合成结局存在关联，尚不能据此判断方向。",
             "disposition": "open", "source_step": 76},
            {"claim_id": "SC04",
             "text": "合成表述四：合成分组在合成指标上优于合成对照。",
             "location": _anchor("讨论", 2, "合成分组优于合成对照"),
             "evidence_ids": ["SE4"], "asserted_strength": 3,
             "limitation_ids": [],
             "rewrite": "合成分组与合成指标之间存在关联。",
             "disposition": "open", "source_step": 76},
            {"claim_id": "SC05",
             "text": "合成表述五：合成结论可推广到全部合成场景。",
             "location": _anchor("讨论", 3, "可推广到全部合成场景"),
             "evidence_ids": [], "asserted_strength": 2,
             "limitation_ids": ["SL3"],
             "rewrite": "合成结论目前只在合成子集内成立，未做外推验证。",
             "disposition": "open", "source_step": 77},
            {"claim_id": "SC06",
             "text": "合成表述六：合成效应由合成通路介导。",
             "location": _anchor("讨论", 4, "合成效应由合成通路介导"),
             "evidence_ids": ["SE404"], "asserted_strength": 3,
             "limitation_ids": ["SL1"],
             "rewrite": "合成效应与合成通路标记同时出现，机制未验证。",
             "disposition": "open", "source_step": 77},
            {"claim_id": "SC07",
             "text": "合成表述七：合成评分与合成等级之间存在关联。",
             "location": _anchor("结果", 3, "合成评分与合成等级相关"),
             "evidence_ids": ["SE5"], "asserted_strength": 2,
             "limitation_ids": [], "rewrite": "", "disposition": "open",
             "source_step": 77},
            {"claim_id": "SC08",
             "text": "合成表述八：合成流程在合成条件下复现同一结果。",
             "location": _anchor("方法", 2, "在合成条件下复现同一结果"),
             "evidence_ids": ["SE6"], "asserted_strength": 4,
             "limitation_ids": [], "rewrite": "", "disposition": "open",
             "source_step": 77},
            {"claim_id": "SC09",
             "text": "合成表述九：合成分组间的合成差异在合成子集内保持一致。",
             "location": _anchor("结果", 4, "合成分组间的合成差异保持一致",
                                 start=340),
             "evidence_ids": ["SE7"], "asserted_strength": 3,
             "limitation_ids": [], "rewrite": "", "disposition": "open",
             "source_step": 77},
            {"claim_id": "SC10",
             "text": "合成表述十：所有合成子集都呈现同一合成趋势。",
             "location": _anchor("结论", 1, "所有合成子集都呈现同一合成趋势"),
             "evidence_ids": ["SE8"], "asserted_strength": 2,
             "limitation_ids": [],
             "rewrite": "部分合成子集呈现同一合成趋势，其余子集未复现。",
             "disposition": "open", "source_step": 77},
        ],
    }


# ---------------------------------------------------------------------------
# 14. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、内核、三类判定、缺位置/缺改法分支、链与渲染。

    合成材料在本函数体内构造；强度匹配计数、矩阵格子、加权 kappa、
    链头与渲染结果均用已知参考值验证。
    """
    cases: list[dict[str, Any]] = []

    payload = _self_test_material()
    cfg = build_config(payload["thresholds"])
    bundle = analyze_redteam(payload, config=cfg)
    evidence = [SupportEvidence.from_dict(row) for row in payload["evidence"]]
    claims = [ClaimRecord.from_dict(row) for row in payload["claims"]]
    evidence_index = index_by(evidence, "evidence_id")
    claim_index = index_by(claims, "claim_id")
    summary = bundle.summary

    # --- A. 规格与固定枚举 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 78))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("eight_document_sections", len(DOC_SECTIONS), 8))
    cases.append(_case("four_claim_strengths", list(CLAIM_STRENGTHS),
                       [1, 2, 3, 4]))
    cases.append(_case("five_support_strengths", list(SUPPORT_STRENGTHS),
                       [0, 1, 2, 3, 4]))
    cases.append(_case("strength_labels_cover_all",
                       sorted(STRENGTH_LABELS) == list(CLAIM_STRENGTHS), True))
    cases.append(_case("two_issue_classes", list(ISSUE_CLASSES),
                       ["evidence_unsupported", "overstated"]))
    cases.append(_case("issue_class_labels",
                       [ISSUE_CLASS_LABELS[c] for c in ISSUE_CLASSES],
                       ["证据不支持", "表述过强"]))

    # --- B. 文本与计数内核（含已知参考值） ---
    cases.append(_case("canonical_json_key_order",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("sha256_known_abc", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223"
                       "b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("levenshtein_kitten_sitting",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abcd"), 4))
    cases.append(_case("normalize_text_collapses_space",
                       normalize_text("  a   b  "), "a b"))
    cases.append(_case("normalize_token_strips_separators",
                       normalize_token(" RT-01 / x "), "rt01x"))
    cases.append(_case("jaccard_known_value",
                       round(jaccard("ab cd", "ab ef"), 6), round(1 / 3, 6)))
    cases.append(_case("text_length_ignores_space",
                       text_length(" 合成表述 "), 4))
    cases.append(_case("parse_strength_alias_code",
                       parse_strength_level("L3"), 3))
    cases.append(_case("parse_strength_alias_word",
                       parse_strength_level("因果外推"), 4))
    cases.append(_case("parse_strength_numeric_string",
                       parse_strength_level("2"), 2))
    cases.append(_case("parse_strength_out_of_range",
                       parse_strength_level("5"), None))
    cases.append(_case("parse_strength_rejects_bool",
                       parse_strength_level(True), None))
    cases.append(_case("strength_label_top", strength_label(4), "因果或外推性"))
    cases.append(_case("strength_code_round",
                       [strength_code(level) for level in CLAIM_STRENGTHS],
                       ["L1", "L2", "L3", "L4"]))
    cases.append(_case("absolute_markers_found",
                       absolute_markers_in("所有子集均一致"), ["所有"]))
    cases.append(_case("absolute_markers_absent",
                       absolute_markers_in("部分子集一致"), []))
    cases.append(_case("safe_ratio_known", safe_ratio(1, 4), 0.25))
    cases.append(_case("safe_ratio_zero_denominator", safe_ratio(3, 0), 0.0))
    cases.append(_case("round_floats_removes_noise",
                       round_floats({"x": 0.1 + 0.2}),
                       {"x": round(0.1 + 0.2, 12)}))
    cases.append(_case("nearest_identifier_hint",
                       nearest_identifier("SE404", ["SE4", "SE8"]), "SE4"))
    cases.append(_case("is_sha256_hex_true", is_sha256_hex(sha256_text("x")),
                       True))
    cases.append(_case("is_sha256_hex_false", is_sha256_hex("xyz"), False))

    # --- C. 二次加权 kappa（已知参考值） ---
    cases.append(_case("kappa_perfect_agreement",
                       quadratic_weighted_kappa([(1, 1), (2, 2), (3, 3)]), 1.0))
    cases.append(_case("kappa_balanced_disagreement",
                       quadratic_weighted_kappa([(1, 1), (1, 2), (2, 1),
                                                 (2, 2)]), 0.0))
    cases.append(_case("kappa_empty", quadratic_weighted_kappa([]), 0.0))
    cases.append(_case("kappa_single_pair",
                       quadratic_weighted_kappa([(4, 1)]), 0.0))
    cases.append(_case("kappa_symmetric_domain",
                       quadratic_weighted_kappa([(0, 0), (4, 4)]), 1.0))
    cases.append(_case("kappa_transpose_invariant",
                       round(quadratic_weighted_kappa(
                           [(1, 2), (3, 2), (4, 1), (2, 2)]), 12),
                       round(quadratic_weighted_kappa(
                           [(2, 1), (2, 3), (1, 4), (2, 2)]), 12)))

    # --- D. 配置与解析（不合规必须抛错，不返回兜底结果） ---
    cases.append(_case("config_default_quote_floor",
                       cfg["min_quote_chars"], 6))
    cases.append(_case("config_default_high_gap", cfg["high_gap"], 2))
    cases.append(_case("invalid_quote_floor_raises", _expect_raises(
        lambda: build_config({"min_quote_chars": 0}), RedTeamInputError), True))
    cases.append(_case("invalid_high_gap_raises", _expect_raises(
        lambda: build_config({"high_gap": 9}), RedTeamInputError), True))
    cases.append(_case("invalid_jaccard_raises", _expect_raises(
        lambda: build_config({"duplicate_claim_jaccard": 0.0}),
        RedTeamInputError), True))
    cases.append(_case("parse_evidence_count", len(evidence), 9))
    cases.append(_case("parse_claim_count", len(claims), 10))
    duplicate_id = copy.deepcopy(payload)
    duplicate_id["claims"][1]["claim_id"] = "SC01"
    cases.append(_case("duplicate_claim_id_raises", _expect_raises(
        lambda: parse_claims(duplicate_id), RedTeamInputError), True))
    bad_id = copy.deepcopy(payload)
    bad_id["claims"][0]["claim_id"] = "1SC"
    cases.append(_case("invalid_claim_id_raises", _expect_raises(
        lambda: parse_claims(bad_id), RedTeamInputError), True))
    missing_key = copy.deepcopy(payload)
    missing_key.pop("claims")
    cases.append(_case("missing_claims_key_raises", _expect_raises(
        lambda: parse_claims(missing_key), RedTeamInputError), True))

    # --- E. 三类判定 ---
    cases.append(_case("bundle_verdicts_count", len(bundle.verdicts), 10))
    cases.append(_case("cleared_count", summary.claim_cleared, 5))
    cases.append(_case("unsupported_count", summary.claim_unsupported, 2))
    cases.append(_case("overstated_count", summary.claim_overstated, 3))
    cases.append(_case("invalid_strength_count", summary.claim_invalid, 0))
    first = bundle.verdict_of("SC01")
    cases.append(_case("cleared_hits_ceiling", (
        first.verdict, first.supported_strength), ("cleared", 3)))
    third = bundle.verdict_of("SC03")
    cases.append(_case("overstated_gap_two",
                       (third.verdict, third.gap()), ("overstated", 2)))
    fourth = bundle.verdict_of("SC04")
    cases.append(_case("overstated_gap_one",
                       (fourth.verdict, fourth.gap()), ("overstated", 1)))
    fifth = bundle.verdict_of("SC05")
    cases.append(_case("unsupported_no_citation",
                       (fifth.verdict, fifth.reason_code),
                       ("evidence_unsupported", "EVIDENCE_NO_CITATION")))
    sixth = bundle.verdict_of("SC06")
    cases.append(_case("unsupported_unknown_id",
                       (sixth.verdict, sixth.reason_code),
                       ("evidence_unsupported", "EVIDENCE_UNKNOWN")))
    cases.append(_case("unknown_id_detail_has_hint",
                       "SE4" in sixth.detail, True))
    cases.append(_case("cleared_ceiling_not_exceeded",
                       bundle.verdict_of("SC08").supported_strength, 4))
    invalid_claim = ClaimRecord(claim_id="SCX", text="合成表述甲",
                                location=LocationAnchor(section="结果",
                                                        paragraph=1,
                                                        quote="合成表述甲引句"),
                                evidence_ids=["SE1"], asserted_strength=7)
    cases.append(_case("invalid_strength_verdict",
                       classify_claim(invalid_claim, evidence_index).verdict,
                       VERDICT_INVALID))

    # --- F. 位置锚点校验 ---
    complete, total = location_completeness(claims, cfg)
    cases.append(_case("all_locations_complete", (complete, total), (10, 10)))
    no_section = copy.deepcopy(payload)
    no_section["claims"][0]["location"]["section"] = ""
    cases.append(_case("missing_section_detected", _expect_codes(
        no_section, cfg, [CODE_LOCATION_SECTION_MISSING]), True))
    no_quote = copy.deepcopy(payload)
    no_quote["claims"][0]["location"]["quote"] = ""
    cases.append(_case("missing_quote_detected", _expect_codes(
        no_quote, cfg, [CODE_LOCATION_QUOTE_MISSING]), True))
    short_quote = copy.deepcopy(payload)
    short_quote["claims"][0]["location"]["quote"] = "短句"
    short_quote["claims"][0]["location"]["char_start"] = None
    short_quote["claims"][0]["location"]["char_end"] = None
    cases.append(_case("short_quote_detected", _expect_codes(
        short_quote, cfg, [CODE_LOCATION_QUOTE_TOO_SHORT]), True))
    bad_span = copy.deepcopy(payload)
    bad_span["claims"][1]["location"]["char_end"] = 999
    cases.append(_case("span_mismatch_detected", _expect_codes(
        bad_span, cfg, [CODE_LOCATION_SPAN_MISMATCH]), True))
    half_span = copy.deepcopy(payload)
    half_span["claims"][1]["location"]["char_end"] = None
    half_span_bundle = analyze_redteam(half_span, config=cfg,
                                       raise_on_blocking=False)
    cases.append(_case("half_span_warning", any(
        item.code == CODE_LOCATION_SPAN_INCOMPLETE
        for item in half_span_bundle.warnings()), True))
    cases.append(_case("location_render_contains_section",
                       "§结果" in claims[0].location.render(), True))
    cases.append(_case("location_render_contains_span",
                       f"[120,{claims[1].location.char_end})"
                       in claims[1].location.render(), True))

    # --- G. 改法生成与校验 ---
    issue_index = {item.claim_id: item for item in bundle.issues}
    overstated_fix = issue_index["SC03"].fix_model()
    cases.append(_case("downgrade_target_two", (
        overstated_fix.action, overstated_fix.target_strength),
        (ACTION_DOWNGRADE, 2)))
    unsupported_fix = issue_index["SC05"].fix_model()
    cases.append(_case("unsupported_action_add_evidence", (
        unsupported_fix.action, unsupported_fix.target_strength),
        (ACTION_ADD_EVIDENCE, 0)))
    cases.append(_case("all_issues_have_location",
                       all(item.has_location() for item in bundle.issues), True))
    cases.append(_case("all_issues_have_fix",
                       all(item.has_fix() for item in bundle.issues), True))
    strict_cfg = dict(cfg)
    strict_cfg["require_rewrite"] = True
    strict_claim = ClaimRecord(claim_id="SCY", text="合成表述乙",
                               location=LocationAnchor(section="讨论",
                                                       paragraph=1,
                                                       quote="合成表述乙引句"),
                               evidence_ids=["SE3"], asserted_strength=4,
                               rewrite="")
    strict_fix = build_fix(strict_claim, classify_claim(strict_claim,
                                                        evidence_index),
                           evidence_index)
    cases.append(_case("fix_incomplete_without_rewrite",
                       fix_is_complete(strict_fix, strict_claim,
                                       strict_cfg)[0], False))
    cases.append(_case("fix_complete_with_rewrite",
                       fix_is_complete(strict_fix, strict_claim, cfg)[0], True))
    bad_target = FixSuggestion(action=ACTION_DOWNGRADE, target_strength=4,
                               directive="合成指令")
    cases.append(_case("fix_target_not_below_claim",
                       fix_is_complete(bad_target, strict_claim, cfg)[0], False))
    cases.append(_case("fix_unknown_action",
                       fix_is_complete(FixSuggestion(action="ignore",
                                                     directive="合成指令"),
                                       strict_claim, cfg)[0], False))

    # --- H. 矩阵与总账 ---
    cases.append(_case("matrix_cell_count", len(bundle.cells), 24))
    cases.append(_case("matrix_claims_sum", summary.matrix_claims, 10))
    cell_4_2 = cell_by_key(bundle.cells, 4, 2)
    cases.append(_case("matrix_cell_4_2", cell_4_2.count if cell_4_2 else -1, 1))
    cell_2_1 = cell_by_key(bundle.cells, 2, 1)
    cases.append(_case("matrix_cell_2_1", cell_2_1.count if cell_2_1 else -1, 1))
    cases.append(_case("issue_total", summary.issue_total, 5))
    cases.append(_case("issue_class_counts", (
        summary.issue_unsupported, summary.issue_overstated), (2, 3)))
    cases.append(_case("severity_counts", (
        summary.issue_high, summary.issue_medium, summary.issue_low),
        (3, 2, 0)))
    cases.append(_case("weighted_severity", summary.weighted_severity, 13))
    cases.append(_case("mean_gap", round(summary.mean_gap, 6),
                       round(4 / 3, 6)))
    cases.append(_case("max_gap", summary.max_gap, 2))
    cases.append(_case("match_rate", round(summary.match_rate, 6), 0.5))
    cases.append(_case("citation_total", summary.citation_total, 9))
    cases.append(_case("citation_density", round(summary.citation_density, 6),
                       0.9))
    cases.append(_case("evidence_orphan", summary.evidence_orphan, 1))
    cases.append(_case("orphan_ratio", round(summary.orphan_ratio, 6),
                       round(1 / 9, 6)))
    cases.append(_case("location_ratio", summary.location_ratio, 1.0))
    cases.append(_case("fix_ratio", summary.fix_ratio, 1.0))
    cases.append(_case("kappa_not_perfect", summary.weighted_kappa < 1.0, True))
    cases.append(_case("open_issue_count", summary.open_issue, 5))
    cases.append(_case("disposition_rate_zero", summary.disposition_rate, 0.0))
    cases.append(_case("meets_target", summary.meets_target, True))

    # --- I. 哈希链、独立重算与探针 ---
    cases.append(_case("chain_length", bundle.chain_check["length"], 5))
    cases.append(_case("chain_head_sha256",
                       is_sha256_hex(bundle.chain_check["head"]), True))
    rows = render_issue_rows(bundle)
    chain_check = verify_issue_chain(rows, bundle.chain_check["genesis"])
    cases.append(_case("chain_verifies", chain_check["ok"], True))
    cases.append(_case("chain_head_matches",
                       chain_check["head"], bundle.chain_check["head"]))
    tampered = copy.deepcopy(rows)
    tampered[0]["directive"] = "被篡改的指令"
    cases.append(_case("chain_tamper_detected",
                       verify_issue_chain(tampered,
                                          bundle.chain_check["genesis"])["ok"],
                       False))
    cases.append(_case("chain_genesis_deterministic",
                       chain_genesis(cfg, claims, evidence)
                       == chain_genesis(build_config(payload["thresholds"]),
                                        claims, evidence), True))
    cases.append(_case("recompute_ok", bundle.recompute_check["ok"], True))
    cases.append(_case("recompute_counts", (
        bundle.recompute_check["checked_claims"],
        bundle.recompute_check["checked_issues"],
        bundle.recompute_check["checked_cells"]), (10, 5, 24)))
    probes = run_detector_probes(payload, cfg)
    cases.append(_case("probe_count", probes["probe_count"], 5))
    cases.append(_case("probes_all_fired", probes["all_fired"], True))
    cases.append(_case("probe_expected_codes",
                       [item["expected_code"] for item in probes["probes"]],
                       [CODE_EVIDENCE_NO_CITATION, CODE_OVERSTATED,
                        CODE_LOCATION_SECTION_MISSING, CODE_FIX_MISSING,
                        CODE_EVIDENCE_UNKNOWN]))

    # --- J. 各条阻断/提醒分支 ---
    empty_claims = copy.deepcopy(payload)
    empty_claims["claims"] = []
    cases.append(_case("no_claims_detected", _expect_codes(
        empty_claims, cfg, [CODE_NO_CLAIMS]), True))
    empty_evidence = copy.deepcopy(payload)
    empty_evidence["evidence"] = []
    cases.append(_case("no_evidence_detected", _expect_codes(
        empty_evidence, cfg, [CODE_NO_EVIDENCE]), True))
    bad_strength = copy.deepcopy(payload)
    bad_strength["claims"][0]["asserted_strength"] = 7
    cases.append(_case("invalid_strength_blocked", _expect_codes(
        bad_strength, cfg, [CODE_CLAIM_STRENGTH_INVALID]), True))
    bad_evidence_strength = copy.deepcopy(payload)
    bad_evidence_strength["evidence"][0]["max_strength"] = 9
    cases.append(_case("invalid_evidence_strength_blocked", _expect_codes(
        bad_evidence_strength, cfg, [CODE_EVIDENCE_STRENGTH_INVALID]), True))
    duplicate_claim = copy.deepcopy(payload)
    duplicate_claim["claims"][1]["text"] = duplicate_claim["claims"][0]["text"]
    duplicate_bundle = analyze_redteam(duplicate_claim, config=cfg,
                                       raise_on_blocking=False)
    cases.append(_case("duplicate_claim_warning", any(
        item.code == CODE_CLAIM_DUPLICATE
        for item in duplicate_bundle.warnings()), True))
    cases.append(_case("orphan_evidence_warning", any(
        item.code == CODE_EVIDENCE_ORPHAN and item.subject_id == "SE9"
        for item in bundle.warnings()), True))
    cases.append(_case("absolute_wording_warning", any(
        item.code == CODE_ABSOLUTE_WORDING
        for item in bundle.warnings()), True))
    bad_disposition = copy.deepcopy(payload)
    bad_disposition["claims"][0]["disposition"] = "closed"
    bad_disposition_bundle = analyze_redteam(bad_disposition, config=cfg,
                                             raise_on_blocking=False)
    cases.append(_case("invalid_disposition_warning", any(
        item.code == CODE_DISPOSITION_INVALID
        for item in bad_disposition_bundle.warnings()), True))
    rejection = copy.deepcopy(payload)
    rejection["claims"][2]["disposition"] = "rejected"
    rejection_bundle = analyze_redteam(rejection, config=cfg,
                                       raise_on_blocking=False)
    cases.append(_case("rejection_without_reason_warning", any(
        item.code == CODE_REJECTION_WITHOUT_REASON
        for item in rejection_bundle.warnings()), True))
    link_cfg = copy.deepcopy(payload)
    link_cfg["claims"][0]["limitation_ids"] = ["SL404"]
    cases.append(_case("unknown_limitation_link_warning", any(
        item.code == CODE_LIMITATION_LINK_UNKNOWN
        for item in analyze_redteam(link_cfg, config=cfg,
                                    raise_on_blocking=False,
                                    known_limitation_ids=["SL1", "SL3"]
                                    ).warnings()), True))
    cases.append(_case("missing_location_raises", _expect_raises(
        lambda: analyze_redteam(no_section, config=cfg),
        ReviewStructureError), True))

    # --- K. 数据模型 JSON 往返 ---
    for label, model in (
            ("location", claims[0].location),
            ("evidence", evidence[0]),
            ("claim", claims[0]),
            ("verdict", bundle.verdicts[0]),
            ("fix", overstated_fix),
            ("issue", bundle.issues[0]),
            ("cell", bundle.cells[0]),
            ("summary", summary),
            ("violation", bundle.violations[0]),
            ("bundle", bundle)):
        cases.append(_case(
            f"{label}_roundtrip",
            type(model).from_dict(model.to_dict()).to_dict(),
            model.to_dict()))
    cases.append(_case("issue_flat_roundtrip",
                       issue_from_flat(issue_flat(bundle.issues[0])).to_dict(),
                       bundle.issues[0].to_dict()))

    # --- L. 渲染与结构化产物 ---
    empty_ctx = argparse.Namespace(data_origins=[])
    document = render_document_md(bundle, {"records": [], "targets": []},
                                  empty_ctx)
    cases.append(_case("document_all_sections",
                       all(f"## {index}. {title}" in document
                           for index, title in enumerate(DOC_SECTIONS, 1)),
                       True))
    cases.append(_case("document_both_issue_classes",
                       all(label in document
                           for label in ISSUE_CLASS_LABELS.values()), True))
    cases.append(_case("document_lists_every_issue",
                       all(item.issue_id in document
                           for item in bundle.issues), True))
    cases.append(_case("document_contains_every_quote",
                       all(display_text(item.quote) in document
                           for item in bundle.issues), True))
    cases.append(_case("document_contains_every_directive",
                       all(display_text(item.fix_model().directive) in document
                           for item in bundle.issues), True))
    cases.append(_case("document_contains_every_rewrite",
                       all(display_text(item.fix_model().rewrite) in document
                           for item in bundle.issues if item.fix_model().rewrite),
                       True))
    cases.append(_case("document_declares_data_origin",
                       "数据来源" in document, True))
    cases.append(_case("document_declares_location_count",
                       "位置完整率" in document, True))
    matrix_payload = render_matrix_payload(bundle, {"records": [],
                                                    "targets": []}, empty_ctx)
    required_matrix_keys = (
        "strength_scale", "cells", "claims", "evidence", "verdicts", "issues",
        "summary", "violations", "chain_check", "recompute_check",
        "linkage_check", "upstream_cross_references", "data_origins")
    cases.append(_case("matrix_payload_keys",
                       all(key in matrix_payload
                           for key in required_matrix_keys), True))
    cases.append(_case("matrix_payload_scale",
                       matrix_payload["strength_scale"]["levels"],
                       [1, 2, 3, 4]))
    claim_rows = render_claim_rows(bundle)
    cases.append(_case("claim_rows_count", len(claim_rows), 10))
    cases.append(_case("claim_rows_fields",
                       set(CLAIM_FIELDS).issubset(set(claim_rows[0])), True))
    issue_rows = render_issue_rows(bundle)
    cases.append(_case("issue_rows_count", len(issue_rows), 5))
    cases.append(_case("issue_rows_fields",
                       set(ISSUE_FIELDS).issubset(set(issue_rows[0])), True))
    verification_payload = render_verification_payload(
        bundle, {"records": [], "targets": []}, cases, probes,
        summarize_violation_codes(bundle),
        read_upstream_limitation_source_offline())
    cases.append(_case("verification_payload_blocking",
                       verification_payload["blocking_count"], 0))
    cases.append(_case("verification_payload_statement",
                       "证据不支持" in verification_payload[
                           "acceptance_statement"], True))

    cases.append(_case("selftest_count_ge_40", len(cases) >= 40, True))
    summary_payload = render_self_test_payload(cases)
    cases.append(_case("selftest_payload_consistent",
                       summary_payload["total"] == len(cases)
                       and summary_payload["passed"] == summary_payload["total"],
                       True))
    return cases


def read_upstream_limitation_source_offline() -> dict[str, Any]:
    """自测用的上游局限来源描述：自测不读文件，如实标记为未核对。"""
    return {"available": False, "reason": "selftest_offline",
            "artifact": "", "checked": False}


# ---------------------------------------------------------------------------
# 15. 步骤类：装载 → 真实计算 → 写产物 → 基于产物内容验收
# ---------------------------------------------------------------------------


class Step078(Step):
    """078 red_team_review：主张强度与证据上限匹配，挑出过度推断。"""

    SPEC_NUM = 78  # 与 steps_data.py 的 num=78 对应（审计按字面量校验）
    requires_human = True
    description = ("把待审表述的主张强度与所引证据的可支撑上限逐条比对，"
                   "分成「证据不支持」「表述过强」「匹配」三类；每条问题"
                   "意见都带位置锚点与改法指令，并区分两类问题独立计数；"
                   "改写仍由作者完成")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: ReviewBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.limitation_ids: list[str] | None = None
        self.limitation_source: dict[str, Any] = {}
        self.cases: list[dict[str, Any]] = []
        self.probes: dict[str, Any] = {}
        self.violation_summary: dict[str, int] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.upstream = collect_upstream_refs(self.ctx, self.payload)
        self.limitation_ids, self.limitation_source = \
            read_upstream_limitation_ids(self.ctx)
        self.bundle = analyze_redteam(
            self.payload, config=self.config,
            known_limitation_ids=self.limitation_ids)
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
            store.write_jsonl(
                ARTIFACT_ISSUES,
                render_issue_rows(self.bundle)),
            store.write_csv(
                ARTIFACT_CLAIMS,
                render_claim_rows(self.bundle),
                fieldnames=list(CLAIM_FIELDS)),
            store.write_json(ARTIFACT_SELFTEST,
                             render_self_test_payload(self.cases)),
            store.write_json(
                ARTIFACT_VERIFICATION,
                render_verification_payload(
                    self.bundle, self.upstream, self.cases, self.probes,
                    self.violation_summary, self.limitation_source)),
        ]

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstreams=list(DEFAULT_UPSTREAM_TARGETS))
        self._load()
        written = self._write()
        assert self.bundle is not None
        summary = self.bundle.summary
        return self.ctx.result(
            artifacts=written,
            metrics={
                "claim_total": summary.claim_total,
                "claim_cleared": summary.claim_cleared,
                "claim_unsupported": summary.claim_unsupported,
                "claim_overstated": summary.claim_overstated,
                "claim_invalid": summary.claim_invalid,
                "issue_total": summary.issue_total,
                "issue_unsupported": summary.issue_unsupported,
                "issue_overstated": summary.issue_overstated,
                "issue_high": summary.issue_high,
                "issue_medium": summary.issue_medium,
                "match_rate": round(summary.match_rate, 6),
                "unsupported_rate": round(summary.unsupported_rate, 6),
                "overstatement_rate": round(summary.overstatement_rate, 6),
                "location_ratio": round(summary.location_ratio, 6),
                "fix_ratio": round(summary.fix_ratio, 6),
                "mean_gap": round(summary.mean_gap, 6),
                "max_gap": summary.max_gap,
                "weighted_kappa": round(summary.weighted_kappa, 6),
                "evidence_total": summary.evidence_total,
                "evidence_orphan": summary.evidence_orphan,
                "matrix_cells": summary.matrix_cells,
                "matrix_claims": summary.matrix_claims,
                "weighted_severity": summary.weighted_severity,
                "blocking_count": len(self.bundle.blocking()),
                "warning_count": len(self.bundle.warnings()),
                "chain_length": self.bundle.chain_check.get("length", 0),
                "chain_ok": self.bundle.chain_check.get("ok", False),
                "recompute_ok": self.bundle.recompute_check.get("ok", False),
                "detector_probes_fired": self.probes.get("all_fired", False),
                "probe_count": self.probes.get("probe_count", 0),
                "upstream_available": self.upstream["available"],
                "upstream_unavailable": self.upstream["unavailable"],
                "limitation_link_checked": bool(self.limitation_source.get(
                    "available")),
                "self_test_passed": sum(1 for item in self.cases
                                        if item["passed"]),
                "self_test_total": len(self.cases),
                "requires_human_review": True,
                "data_origin": "SYNTHETIC_SELFTEST"
                               if self.bundle.synthetic else "RESEARCHER_INPUT",
            },
            note=("每条问题意见都带位置锚点与改法；「证据不支持」与「表述过强」"
                  "分章分计数；改写与意见关闭仍需作者完成，程序不代写句子"),
        )

    def _checks(self) -> list[Check]:
        """把验收标准转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        main_text = self.store.read_text(ARTIFACT_MAIN)
        matrix = self.store.read_json(ARTIFACT_MATRIX)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        claim_rows = io.read_csv(self.store.resolve(ARTIFACT_CLAIMS))
        issue_rows = io.read_jsonl(self.store.resolve(ARTIFACT_ISSUES))

        config = dict(matrix.get("config", {}))
        evidence = [SupportEvidence.from_dict(row)
                    for row in matrix.get("evidence", [])]
        claims = [ClaimRecord.from_dict(row)
                  for row in matrix.get("claims", [])]
        verdicts = [ClaimVerdict.from_dict(row)
                    for row in matrix.get("verdicts", [])]
        issues = [IssueRecord.from_dict(row)
                  for row in matrix.get("issues", [])]
        cells = [MatchCell.from_dict(row) for row in matrix.get("cells", [])]
        stored_summary = dict(matrix.get("summary", {}))
        evidence_index = index_by(evidence, "evidence_id")
        claim_index = index_by(claims, "claim_id")
        high_gap = int(config.get("high_gap", 2))

        # 1. 结构化产物契约
        required_keys = (
            "config", "strength_scale", "cells", "claims", "evidence",
            "verdicts", "issues", "summary", "violations", "chain_check",
            "recompute_check", "linkage_check", "upstream_cross_references",
            "data_origins")
        checks.append(Check(
            "strength_matrix_schema_complete",
            all(key in matrix for key in required_keys)
            and int(stored_summary.get("claim_total", -1)) == len(claims)
            and int(stored_summary.get("issue_total", -1)) == len(issues)
            and len(verdicts) == len(claims)
            and matrix.get("issue_classes") == list(ISSUE_CLASSES),
            f"矩阵含 {sum(1 for k in required_keys if k in matrix)}"
            f"/{len(required_keys)} 个必需字段，表述 {len(claims)} 条、"
            f"判定 {len(verdicts)} 条、意见 {len(issues)} 条",
            ARTIFACT_MATRIX))

        # 2. 主产物章节齐全
        sections_ok = all(f"## {index}. {title}" in main_text
                          for index, title in enumerate(DOC_SECTIONS, 1))
        checks.append(Check(
            "redteam_document_sections_complete",
            sections_ok,
            f"意见清单含 {sum(1 for t in DOC_SECTIONS if t in main_text)}"
            f"/{len(DOC_SECTIONS)} 个规定章节",
            ARTIFACT_MAIN))

        # 3. 强度等级口径公开
        scale = matrix.get("strength_scale", {})
        checks.append(Check(
            "strength_scale_declared",
            scale.get("levels") == list(CLAIM_STRENGTHS)
            and scale.get("support_levels") == list(SUPPORT_STRENGTHS)
            and matrix.get("supported_columns")
            == [item if item is not None else "NONE"
                for item in matrix_supported_columns()],
            f"公开主张等级 {scale.get('levels')}、支撑等级 "
            f"{scale.get('support_levels')}",
            ARTIFACT_MATRIX))

        # 4. 判定可复算
        fresh_verdicts = [classify_claim(item, evidence_index)
                          for item in claims]
        left = [(item.claim_id, item.verdict, item.asserted_strength,
                 item.supported_strength, item.gap()) for item in verdicts]
        right = [(item.claim_id, item.verdict, item.asserted_strength,
                  item.supported_strength, item.gap())
                 for item in fresh_verdicts]
        checks.append(Check(
            "classification_recomputed_from_artifact",
            bool(claims) and left == right,
            f"从产物重算 {len(fresh_verdicts)} 条判定，"
            f"与存储判定{'一致' if left == right else '不一致'}",
            ARTIFACT_MATRIX))

        # 5. 两类问题分开计数
        unsupported_issues = [item for item in issues
                              if item.issue_class == ISSUE_CLASS_UNSUPPORTED]
        overstated_issues = [item for item in issues
                             if item.issue_class == ISSUE_CLASS_OVERSTATED]
        counts_ok = (
            int(stored_summary.get("issue_unsupported", -1))
            == len(unsupported_issues)
            and int(stored_summary.get("issue_overstated", -1))
            == len(overstated_issues)
            and int(stored_summary.get("issue_total", -1)) == len(issues))
        checks.append(Check(
            "issue_classes_counted_separately",
            counts_ok
            and "## 3. 证据不支持清单" in main_text
            and "## 4. 表述过强清单" in main_text,
            f"证据不支持 {len(unsupported_issues)} 条、表述过强 "
            f"{len(overstated_issues)} 条，与总账字段"
            f"{'一致' if counts_ok else '不一致'}；两章独立存在",
            ARTIFACT_MAIN))

        # 6. 每条意见都有位置
        location_ok = all(item.has_location() for item in issues) and all(
            item.anchor().render() in main_text for item in issues)
        checks.append(Check(
            "every_issue_has_location_anchor",
            bool(issues) and location_ok
            and sum(1 for item in issues
                    if item.anchor().is_complete(
                        int(config.get("min_quote_chars", 6))))
            == len(issues),
            f"{len(issues)} 条意见全部带章节+段落+够长引句，"
            f"且位置串出现在意见清单正文",
            ARTIFACT_MAIN))

        # 7. 每条意见都有改法
        fix_ok = all(item.has_fix() for item in issues) and all(
            display_text(item.fix_model().directive) in main_text
            for item in issues)
        fix_complete = sum(
            1 for item in issues
            if normalize_token(item.claim_id) in claim_index
            and fix_is_complete(item.fix_model(),
                                claim_index[normalize_token(item.claim_id)],
                                config)[0])
        checks.append(Check(
            "every_issue_has_actionable_fix",
            bool(issues) and fix_ok and fix_complete == len(issues),
            f"{len(issues)} 条意见的改法指令均出现在正文，"
            f"复算可交付改法 {fix_complete} 条",
            ARTIFACT_MAIN))

        # 8. 表述过强的降级目标复算
        overstated_ok = all(
            int(item.fix_model().target_strength)
            == int(item.supported_strength)
            and int(item.fix_model().target_strength)
            < int(item.asserted_strength)
            for item in overstated_issues)
        checks.append(Check(
            "overstated_targets_recomputed",
            bool(overstated_issues) and overstated_ok
            and all(item.fix_model().action == ACTION_DOWNGRADE
                    for item in overstated_issues),
            f"{len(overstated_issues)} 条表述过强意见的降级目标"
            f"全部等于证据上限且低于主张强度="
            f"{overstated_ok}",
            ARTIFACT_ISSUES))

        # 9. 证据不支持的改法复算
        unsupported_ok = all(
            item.fix_model().action == ACTION_ADD_EVIDENCE
            and int(item.fix_model().target_strength) == 0
            for item in unsupported_issues)
        checks.append(Check(
            "unsupported_actions_recomputed",
            bool(unsupported_issues) and unsupported_ok,
            f"{len(unsupported_issues)} 条证据不支持意见均为"
            f"补证据或删除类改法={unsupported_ok}",
            ARTIFACT_ISSUES))

        # 10. 矩阵格与总账可复算
        fresh_cells = compute_matrix(fresh_verdicts)
        cells_ok = [item.to_dict() for item in fresh_cells] \
            == [item.to_dict() for item in cells]
        fresh_summary = compute_summary(claims, fresh_verdicts, issues,
                                        evidence, fresh_cells, config)
        summary_ok = round_floats(fresh_summary.to_dict()) \
            == round_floats(stored_summary)
        checks.append(Check(
            "matrix_and_summary_recomputed",
            cells_ok and summary_ok
            and sum(cell.count for cell in fresh_cells)
            == len(claims) - fresh_summary.claim_invalid,
            f"矩阵 {len(fresh_cells)} 格复算一致={cells_ok}，"
            f"总账复算一致={summary_ok}，格计数 "
            f"{sum(cell.count for cell in fresh_cells)}",
            ARTIFACT_MATRIX))

        # 11. 意见链可复算
        genesis = str(matrix.get("chain_check", {}).get("genesis", ""))
        chain = verify_issue_chain(issue_rows, genesis)
        checks.append(Check(
            "issue_chain_recomputable",
            len(issue_rows) == len(issues) and chain["ok"]
            and chain["head"] == matrix.get("chain_check", {}).get("head")
            and chain["length"] == len(issues),
            f"意见链 {chain['length']} 条，链头"
            f"{'一致' if chain['head'] == matrix.get('chain_check', {}).get('head') else '不一致'}",
            ARTIFACT_ISSUES))

        # 12. 独立重算
        recompute = matrix.get("recompute_check", {})
        checks.append(Check(
            "independent_recompute_passed",
            bool(recompute.get("ok"))
            and int(recompute.get("checked_claims", 0)) == len(claims)
            and int(recompute.get("checked_issues", 0)) == len(issues)
            and int(recompute.get("checked_cells", 0)) == len(cells),
            f"独立重算 {recompute.get('checked_claims', 0)} 条表述、"
            f"{recompute.get('checked_issues', 0)} 条意见、"
            f"{recompute.get('checked_cells', 0)} 格矩阵，"
            f"差异 {len(recompute.get('mismatches', []))} 项",
            ARTIFACT_MATRIX))

        # 13. 破坏性探针
        probes = verification.get("detector_probes", {})
        checks.append(Check(
            "detector_probes_all_fired",
            int(probes.get("probe_count", 0)) >= 5
            and bool(probes.get("all_fired"))
            and all(item.get("fired") for item in probes.get("probes", [])),
            f"{probes.get('fired_count', 0)}/{probes.get('probe_count', 0)}"
            " 个探针触发预期阻断代码",
            ARTIFACT_VERIFICATION))

        # 14. 上游登记
        refs = matrix.get("upstream_cross_references", {})
        ref_records = refs.get("records", [])
        checks.append(Check(
            "upstream_references_recorded",
            len(ref_records) == len(DEFAULT_UPSTREAM_TARGETS)
            and all("reason" in row for row in ref_records)
            and int(refs.get("available", 0)) + int(refs.get("unavailable", 0))
            == len(ref_records),
            f"上游 {len(ref_records)} 个目标登记可用 {refs.get('available')}"
            f" / 不可用 {refs.get('unavailable')}",
            ARTIFACT_MATRIX))

        # 15. 局限交叉核对状态如实记录
        linkage = matrix.get("linkage_check", {})
        checks.append(Check(
            "limitation_linkage_declared",
            "checked" in linkage and bool(linkage.get("note"))
            and ("交叉核对" in main_text),
            f"局限交叉核对状态 checked={linkage.get('checked')}，"
            f"未知编号 {len(linkage.get('unknown', []))} 个",
            ARTIFACT_MATRIX))

        # 16. 无阻断缺陷且计数自洽
        blocking_from_matrix = [row for row in matrix.get("violations", [])
                                if row.get("severity") == SEVERITY_BLOCKING]
        counts_consistent = (
            len(matrix.get("violations", []))
            == int(verification.get("blocking_count", -1))
            + int(verification.get("warning_count", -1)))
        checks.append(Check(
            "no_blocking_defects_remain",
            bool(claims) and not blocking_from_matrix
            and int(verification.get("blocking_count", -1)) == 0
            and not verification.get("blocking_codes")
            and counts_consistent,
            f"阻断级缺陷 {verification.get('blocking_count')} 条，"
            f"提醒级 {verification.get('warning_count')} 条，"
            f"违规计数一致={counts_consistent}",
            ARTIFACT_VERIFICATION))

        # 17. 判定 CSV 与 JSON 一致
        csv_ids = [row.get("claim_id", "") for row in claim_rows]
        verdict_map = {item.claim_id: item for item in verdicts}
        csv_ok = (
            len(claim_rows) == len(claims)
            and set(csv_ids) == {item.claim_id for item in claims}
            and all(row.get("verdict", "")
                    == verdict_map[row.get("claim_id", "")].verdict
                    for row in claim_rows
                    if row.get("claim_id", "") in verdict_map)
            and all(row.get("issue_id", "")
                    == verdict_map[row.get("claim_id", "")].issue_id
                    for row in claim_rows
                    if row.get("claim_id", "") in verdict_map))
        checks.append(Check(
            "claim_verdict_csv_matches_json",
            csv_ok,
            f"判定明细 {len(claim_rows)} 行，与 JSON 判定逐条一致={csv_ok}",
            ARTIFACT_CLAIMS))

        # 18. 主产物逐条列出表述
        checks.append(Check(
            "document_lists_every_claim",
            bool(claims) and all(item.claim_id in main_text for item in claims),
            f"意见清单逐条列出 {len(claims)} 条待审表述编号",
            ARTIFACT_MAIN))

        # 19. 证据登记完整披露
        checks.append(Check(
            "evidence_registry_disclosed",
            bool(evidence) and all(item.evidence_id in main_text
                                   for item in evidence)
            and "未引用" in main_text,
            f"证据库 {len(evidence)} 条全部出现在清单，"
            f"其中未引用 {fresh_summary.evidence_orphan} 条",
            ARTIFACT_MAIN))

        # 20. 数据来源声明一致
        origin = str(matrix.get("data_origin", ""))
        checks.append(Check(
            "report_declares_data_origin",
            origin in main_text and "数据来源" in main_text
            and any(item.get("origin") == origin
                    for item in matrix.get("data_origins", [])),
            f"清单与 JSON 一致声明数据来源 {origin}",
            ARTIFACT_MAIN))

        # 21. 内嵌自测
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


STEP_CLASS = Step078


# ---------------------------------------------------------------------------
# 16. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 078 red_team_review：主张强度匹配与过度推断清单")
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
