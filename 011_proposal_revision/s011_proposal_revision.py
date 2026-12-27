# -*- coding: utf-8 -*-
"""步骤 011/100 · proposal_revision（按导师意见修订开题报告）。

规格（唯一来源：项目根 steps_data.py 的 num=11 记录，本模块不复制假规格）：
    职责  : 按意见修改，补方法论证
    输入  : 009 开题报告 + 010 审阅意见表
    输出  : 开题报告 v2
    产物  : outputs/011_proposal_v2.pdf
    验收  : 必须改项 100% 闭环；建议改项有采纳/不采纳理由

本模块把「评审意见 + 逐条回应 + v1/v2 章节全文」变成一份可追溯、可复算、
带程序化验收的修订记录。它真实完成的软件工作有六项：

    1. 评审意见逐条回应绑定：每条意见（必须改 / 建议改 / 讨论）按其
       change_id 绑定到唯一一条决策，校验理由是否达标、绑定到哪个章节。
    2. 版本差异比对：对 v1 与 v2 的每一章节做纯标准库 LCS 序列 diff，
       产出逐行增删改操作、变更比例与可重放的操作序列。
    3. 未回应意见检测：列出的每条意见都必须在决策表中出现，缺失即显式列出。
    4. 修订前后指纹：对 v1/v2 的全文、逐章节文本计算 SHA-256 与词元指纹，
       使版本差异可核验、可追溯。
    5. 章节结构与五要素校验：必需章节齐全、顺序合法、长度达标，并逐一校验
       开题报告五项基本要素是否落实。
    6. 产物：用纯标准库构造真正合法的 PDF 1.4（Catalog/Pages/Page/Contents/
       Font/Info 对象表 + 内容流 + 精确字节偏移 xref + trailer + %%EOF），
       并对生成字节做逐对象偏移与 /Length 一致性自检；同时写出 .md 全文。

它明确不做、也绝不伪装做的事：
    * 不替研究者撰写修订文字。v1/v2 章节正文、评审意见、回应理由、方法论证
      全部来自 ``selftest_inputs/011_input.json``（自检）或 ``inputs/``（真实），
      缺输入即由框架抛 EvidenceError 阻塞，程序不代填任何内容。
    * 不把「文本改动」说成「意见已落实」。必须改项的闭环要求同时满足：有决策、
      理由达标、绑定章节、且该章节 v1→v2 确有 diff 操作。
    * 不把 .md 改名成 .pdf。PDF 由本模块的对象表写入器真实生成，并记录
      startxref 偏移与每个对象的字节偏移供复核。
    * 不把自检合成数据冒充科研材料：所有产物标记 data_origin，
      selftest 模式标记 SYNTHETIC_SELFTEST。

模块自包含：仅依赖执行框架 research_agent.core / io / spec 与 Python 标准库；
所有规范化、LCS diff、指纹、校验、PDF 构造、渲染、自测均在本文件内实现，可直接单跑：

    python 011_proposal_revision/s011_proposal_revision.py --self-test
    python 011_proposal_revision/s011_proposal_revision.py --selftest
    python -m research_agent run 011 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（011_proposal_revision/），不是 Python 包。
# 加入项目根，使 `python 011_proposal_revision/s011_proposal_revision.py --self-test`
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
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量与编译期正则（方法学参数；运行期可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 11
SLUG = "proposal_revision"
INPUT_NAME = "011_input"

# 主产物名与 spec_of(STEP_NUM).artifact_rel 保持一致（self_test 中断言相等）。
ARTIFACT_PDF = "011_proposal_v2.pdf"
ARTIFACT_MD = "011_proposal_v2.md"
ARTIFACT_DATASET = "011_revision_dataset.json"
ARTIFACT_BINDING_CSV = "011_change_binding.csv"
ARTIFACT_DIFF_JSON = "011_section_diff.json"
ARTIFACT_DIFF_CSV = "011_diff_ops.csv"
ARTIFACT_FINGERPRINT_JSON = "011_fingerprints.json"
ARTIFACT_CLOSURE_CSV = "011_closure.csv"
ARTIFACT_PDF_CHECK = "011_pdf_check.json"
ARTIFACT_VERIFICATION = "011_verification.json"
ARTIFACT_SELFTEST = "011_self_test.json"

# 意见类别、决策动作、严重度、状态枚举。
CHANGE_CATEGORIES = frozenset({"must", "should", "discuss"})
REQUIRED_CATEGORY = "must"
DECISION_ACTIONS = frozenset({"adopt", "reject", "discuss", "defer"})
ADOPT_ACTION = "adopt"
SEVERITIES = ("high", "medium", "low")
CLOSURE_CLOSED = "closed"
CLOSURE_OPEN = "open"
CLOSURE_UNRESPONDED = "unresponded"

# 开题报告的必需章节与固定顺序；渲染与结构校验共用一个数据源。
SECTION_ORDER = (
    "background", "objectives", "methods",
    "expected_results", "timeline", "risks",
)
SECTION_TITLES = {
    "background": "研究背景与意义",
    "objectives": "研究目标",
    "methods": "研究内容与方法",
    "expected_results": "预期成果与创新点",
    "timeline": "研究计划与进度",
    "risks": "风险与可行性",
}

# 五要素校验规则：(要素键, 要素名, 关联章节键, 命中关键词)。
# 这些是结构校验常量（方法学规则），不是任何研究数据或结论。
FIVE_ELEMENTS = (
    ("background", "研究背景与意义", ("background",),
     ("背景", "意义", "现状", "基础任务", "困难", "稀疏", "对照")),
    ("objective", "研究目标", ("objectives",),
     ("目标", "拟", "旨在", "选型", "依据", "课题")),
    ("method", "研究内容与方法", ("methods",),
     ("方法", "路线", "微调", "评测", "指标", "基线", "检索")),
    ("expected", "预期成果与创新", ("expected_results",),
     ("预期", "成果", "贡献", "框架", "流程", "建议", "创新")),
    ("plan", "研究计划与风险", ("timeline", "risks"),
     ("计划", "里程碑", "月", "风险", "合规", "稳健", "进度")),
)

MIN_RATIONALE_CHARS = 12
MIN_SECTION_CHARS = 20
MIN_METHOD_ARGUMENT_CHARS = 20
MIN_CHANGE_DESCRIPTION_CHARS = 6
MIN_PROJECT_TITLE_CHARS = 4
DEFAULT_REFERENCE_DATE = ""
DEFAULT_DIFF_CONTEXT = 3

# PDF 1.4 排版参数。
PDF_FONT_SIZE = 11
PDF_LEADING = 14
PDF_LINES_PER_PAGE = 46
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_MARGIN_X = 50
PDF_TOP_Y = 742
PDF_MAX_LINE_CHARS = 92
PDF_PRODUCER = "research_agent stdlib pdf14"
PDF_BOLD_MARKER = "## "
PDF_HEADER_MARKER = "# "

# 编译期正则。
CHANGE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,15}$")
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_RE = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
VERSION_RE = re.compile(r"^v\d+(?:\.\d+)*$", re.IGNORECASE)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EVIDENCE_REF_RE = re.compile(r"^[A-Za-z0-9_.:#/\-]+$")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]")
MARKDOWN_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
WHITESPACE_RE = re.compile(r"\s+")
ASCII_PRINTABLE_RE = re.compile(r"^[\x20-\x7e]+$")
STREAM_LINE_SPLIT_RE = re.compile(r"\r\n|\r|\n")

# 中文标点 -> ASCII 转写表（PDF 使用 Helvetica/WinAnsi，正文中文以 .md 为准）。
CJK_PUNCT_TO_ASCII = {
    "，": ",", "。": ".", "、": ",", "；": ";", "：": ":", "？": "?",
    "！": "!", "（": "(", "）": ")", "【": "[", "】": "]", "《": "<",
    "》": ">", "“": '"', "”": '"', "‘": "'", "’": "'", "—": "-",
    "－": "-", "…": "...", "·": ".", "　": " ", "\u3000": " ",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
}

SELFTEST_NOTICE = "SYNTHETIC SELFTEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"

# CSV 列名（固定顺序，便于复算）。
BINDING_CSV_FIELDS = (
    "change_id", "category", "severity", "section", "action",
    "is_responded", "rationale_ok", "bound_section", "section_changed",
    "closure_status", "issue_count",
)
DIFF_CSV_FIELDS = (
    "section_key", "op_index", "op", "text",
)
CLOSURE_CSV_FIELDS = (
    "change_id", "category", "action", "closure_status", "reason",
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class RevisionSchemaError(ValueError):
    """输入材料结构不符合 011 schema（缺字段、类型错、声明缺失）。"""


class ChangeBindingError(KeyError):
    """评审意见与回应决策无法一一绑定（重复 id / 孤儿决策）。"""


class ClosureError(RuntimeError):
    """必须改项未闭环或建议改项缺理由，验收不通过。"""


class RationaleError(ValueError):
    """回应理由为空、过短或与动作不自洽。"""


class SectionStructureError(ValueError):
    """章节结构或五要素校验失败。"""


class PdfBuildError(RuntimeError):
    """PDF 1.4 字节构造失败或自检不通过。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class ChangeItem:
    """一条评审意见。

    ``change_id`` 全局唯一；``category`` 区分必须改 / 建议改 / 讨论；
    ``section`` 指向被要求修改的章节键（用于闭环时核对 diff）。
    """

    change_id: str = ""
    description: str = ""
    category: str = "should"
    severity: str = "medium"
    section: str = ""
    reviewer: str = ""
    raised_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "description": self.description,
            "category": self.category,
            "severity": self.severity,
            "section": self.section,
            "reviewer": self.reviewer,
            "raised_at": self.raised_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeItem":
        return cls(
            change_id=str(payload.get("change_id", "")),
            description=str(payload.get("description", "")),
            category=str(payload.get("category", "should")),
            severity=str(payload.get("severity", "medium")),
            section=str(payload.get("section", "")),
            reviewer=str(payload.get("reviewer", "")),
            raised_at=str(payload.get("raised_at", "")),
        )

    @property
    def is_required(self) -> bool:
        return self.category == REQUIRED_CATEGORY

    @property
    def is_suggested(self) -> bool:
        return self.category in {"should", "discuss"}

    @property
    def identity(self) -> str:
        return self.change_id.strip()


@dataclass
class RevisionDecision:
    """对一条评审意见的回应决策。

    ``action`` 取 adopt/reject/discuss/defer；``rationale`` 是采纳或不采纳
    的理由；``bound_section`` 记录本次修订落到哪一篇章节，供 diff 核对。
    """

    change_id: str = ""
    action: str = "discuss"
    rationale: str = ""
    evidence_ref: str = ""
    decided_by: str = ""
    decided_at: str = ""
    bound_section: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "action": self.action,
            "rationale": self.rationale,
            "evidence_ref": self.evidence_ref,
            "decided_by": self.decided_by,
            "decided_at": self.decided_at,
            "bound_section": self.bound_section,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionDecision":
        return cls(
            change_id=str(payload.get("change_id", "")),
            action=str(payload.get("action", "discuss")),
            rationale=str(payload.get("rationale", "")),
            evidence_ref=str(payload.get("evidence_ref", "")),
            decided_by=str(payload.get("decided_by", "")),
            decided_at=str(payload.get("decided_at", "")),
            bound_section=str(payload.get("bound_section", "")),
        )

    @property
    def has_rationale(self) -> bool:
        return len(self.rationale.strip()) >= MIN_RATIONALE_CHARS

    @property
    def is_adopted(self) -> bool:
        return self.action == ADOPT_ACTION

    @property
    def identity(self) -> str:
        return self.change_id.strip()


@dataclass
class Section:
    """一个章节的 v1/v2 全文与元信息。"""

    key: str = ""
    title: str = ""
    v1_text: str = ""
    v2_text: str = ""
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "v1_text": self.v1_text,
            "v2_text": self.v2_text,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Section":
        return cls(
            key=str(payload.get("key", "")),
            title=str(payload.get("title", "")),
            v1_text=str(payload.get("v1_text", "")),
            v2_text=str(payload.get("v2_text", "")),
            order=int(payload.get("order", 0)),
        )

    @property
    def changed(self) -> bool:
        return normalize_whitespace(self.v1_text) != normalize_whitespace(self.v2_text)

    @property
    def v1_len(self) -> int:
        return len(self.v1_text)

    @property
    def v2_len(self) -> int:
        return len(self.v2_text)


@dataclass
class ChangeBinding:
    """一条意见与其决策、章节 diff 的绑定结果（逐条回应绑定的产物）。"""

    change_id: str = ""
    category: str = "should"
    action: str = ""
    is_responded: bool = False
    rationale_ok: bool = False
    bound_section: str = ""
    section_changed: bool = False
    closure_status: str = CLOSURE_OPEN
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "category": self.category,
            "action": self.action,
            "is_responded": self.is_responded,
            "rationale_ok": self.rationale_ok,
            "bound_section": self.bound_section,
            "section_changed": self.section_changed,
            "closure_status": self.closure_status,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeBinding":
        return cls(
            change_id=str(payload.get("change_id", "")),
            category=str(payload.get("category", "should")),
            action=str(payload.get("action", "")),
            is_responded=bool(payload.get("is_responded", False)),
            rationale_ok=bool(payload.get("rationale_ok", False)),
            bound_section=str(payload.get("bound_section", "")),
            section_changed=bool(payload.get("section_changed", False)),
            closure_status=str(payload.get("closure_status", CLOSURE_OPEN)),
            issues=[str(x) for x in payload.get("issues", [])],
        )

    @property
    def is_closed(self) -> bool:
        return self.closure_status == CLOSURE_CLOSED

    @property
    def issue_count(self) -> int:
        return len(self.issues)


@dataclass
class SectionDiff:
    """逐章节 LCS 文本 diff 结果。

    ``ops`` 是可重放的操作序列，元素为 ``[op, token]``，其中 op 取
    equal / delete / insert。从 v1 词元序列重放 ops 必须精确得到 v2 词元序列，
    这条性质由 ``diff_replay`` 与验收断言共同保证。
    """

    section_key: str = ""
    ops: list[list[str]] = field(default_factory=list)
    added: int = 0
    removed: int = 0
    unchanged: int = 0
    change_ratio: float = 0.0
    v1_tokens: int = 0
    v2_tokens: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_key": self.section_key,
            "ops": [list(op) for op in self.ops],
            "added": self.added,
            "removed": self.removed,
            "unchanged": self.unchanged,
            "change_ratio": self.change_ratio,
            "v1_tokens": self.v1_tokens,
            "v2_tokens": self.v2_tokens,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SectionDiff":
        return cls(
            section_key=str(payload.get("section_key", "")),
            ops=[[str(p[0]), str(p[1])] for p in payload.get("ops", [])],
            added=int(payload.get("added", 0)),
            removed=int(payload.get("removed", 0)),
            unchanged=int(payload.get("unchanged", 0)),
            change_ratio=float(payload.get("change_ratio", 0.0)),
            v1_tokens=int(payload.get("v1_tokens", 0)),
            v2_tokens=int(payload.get("v2_tokens", 0)),
        )

    @property
    def has_changes(self) -> bool:
        return self.added > 0 or self.removed > 0

    @property
    def op_count(self) -> int:
        return len(self.ops)


@dataclass
class Fingerprint:
    """一段文本（或一组章节）的确定性指纹，用于修订前后比对。"""

    label: str = ""
    sha256: str = ""
    char_count: int = 0
    token_count: int = 0
    token_sha256: str = ""
    section_count: int = 0
    per_section: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "sha256": self.sha256,
            "char_count": self.char_count,
            "token_count": self.token_count,
            "token_sha256": self.token_sha256,
            "section_count": self.section_count,
            "per_section": dict(self.per_section),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Fingerprint":
        return cls(
            label=str(payload.get("label", "")),
            sha256=str(payload.get("sha256", "")),
            char_count=int(payload.get("char_count", 0)),
            token_count=int(payload.get("token_count", 0)),
            token_sha256=str(payload.get("token_sha256", "")),
            section_count=int(payload.get("section_count", 0)),
            per_section={str(k): str(v)
                         for k, v in payload.get("per_section", {}).items()},
        )

    @property
    def digest_prefix(self) -> str:
        return self.sha256[:12]


@dataclass
class ProposalRevision:
    """011 的顶层数据集：一次开题报告修订的全部录入材料。

    嵌套结构全部通过显式 to_dict / from_dict 往返；``sections`` 按
    ``section_order`` 排序，便于渲染与结构校验共享同一顺序。
    """

    project_title: str = ""
    research_question: str = ""
    revision_meta: dict[str, Any] = field(default_factory=dict)
    section_order: list[str] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    required_changes: list[ChangeItem] = field(default_factory=list)
    suggested_changes: list[ChangeItem] = field(default_factory=list)
    decisions: list[RevisionDecision] = field(default_factory=list)
    method_argument: str = ""
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_title": self.project_title,
            "research_question": self.research_question,
            "revision_meta": dict(self.revision_meta),
            "section_order": list(self.section_order),
            "sections": [s.to_dict() for s in self.sections],
            "required_changes": [c.to_dict() for c in self.required_changes],
            "suggested_changes": [c.to_dict() for c in self.suggested_changes],
            "decisions": [d.to_dict() for d in self.decisions],
            "method_argument": self.method_argument,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProposalRevision":
        return cls(
            project_title=str(payload.get("project_title", "")),
            research_question=str(payload.get("research_question", "")),
            revision_meta=dict(payload.get("revision_meta", {})),
            section_order=[str(x) for x in payload.get("section_order", [])],
            sections=[Section.from_dict(x) for x in payload.get("sections", [])],
            required_changes=[ChangeItem.from_dict(x)
                              for x in payload.get("required_changes", [])],
            suggested_changes=[ChangeItem.from_dict(x)
                               for x in payload.get("suggested_changes", [])],
            decisions=[RevisionDecision.from_dict(x)
                       for x in payload.get("decisions", [])],
            method_argument=str(payload.get("method_argument", "")),
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            config=dict(payload.get("config", {})),
        )

    @property
    def all_changes(self) -> list[ChangeItem]:
        return list(self.required_changes) + list(self.suggested_changes)

    @property
    def section_map(self) -> dict[str, Section]:
        return {s.key: s for s in self.sections}

    @property
    def v1_full_text(self) -> str:
        return "\n".join(s.v1_text for s in self.sections)

    @property
    def v2_full_text(self) -> str:
        return "\n".join(s.v2_text for s in self.sections)

    @property
    def change_index(self) -> dict[str, ChangeItem]:
        return {c.change_id: c for c in self.all_changes}

    @property
    def decision_index(self) -> dict[str, RevisionDecision]:
        return {d.change_id: d for d in self.decisions}


# ---------------------------------------------------------------------------
# 3. 文本规范化与序列算法（全部在本文件内联实现，仅用标准库）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠连续空白为单个空格，并去掉首尾空白。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 折叠全角/兼容字符，便于标识符与词元稳定比较。"""
    return unicodedata.normalize("NFKC", str(text))


def _transcribe_char(ch: str) -> str:
    """把单个字符转写为 Helvetica/WinAnsi 可安全承载的 ASCII 字符。"""
    if ch in CJK_PUNCT_TO_ASCII:
        return CJK_PUNCT_TO_ASCII[ch]
    code = ord(ch)
    if 32 <= code <= 126:
        return ch
    if ch in "\t\r\n":
        return " "
    decomposed = unicodedata.normalize("NFKD", ch)
    base_chars = [c for c in decomposed
                  if 32 <= ord(c) <= 126 and not unicodedata.combining(c)]
    if base_chars:
        return "".join(base_chars)
    return "?"


def ascii_transcribe(text: str) -> str:
    """把任意 Unicode 文本转成纯 ASCII 转写串。

    中文等非 ASCII 字符按契约要求做 ASCII 转写（不可分解者写为 ``?``），
    完整中文原文保存在同名 .md 全文中。括号与反斜杠保留给 ``_pdf_escape``
    单独转义，避免转写与转义职责混淆。
    """
    return "".join(_transcribe_char(ch) for ch in str(text))


def wrap_text(line: str, width: int = PDF_MAX_LINE_CHARS) -> list[str]:
    """按显示宽度折行：优先在空格处断开，无空格时硬切，保证不丢字符。"""
    if width < 1:
        raise ValueError("折行宽度必须为正整数")
    stripped = str(line).rstrip()
    if not stripped:
        return [" "]
    if len(stripped) <= width:
        return [stripped]
    result: list[str] = []
    rest = stripped
    while len(rest) > width:
        cut = rest.rfind(" ", 0, width + 1)
        if cut <= 0:
            cut = width
        chunk = rest[:cut].rstrip()
        result.append(chunk if chunk else " ")
        rest = rest[cut:].lstrip()
        if not rest:
            break
    if rest:
        result.append(rest)
    return result


def tokenize(text: str) -> list[str]:
    """中英文混合分词：拉丁词/数字为一个词元，每个 CJK 单字为一个词元。"""
    folded = normalize_whitespace(fold_unicode(str(text)))
    return [m.group(0) for m in WORD_RE.finditer(folded)]


def normalize_tokens(text: str) -> list[str]:
    """规范化后转小写词元序列，作为 LCS diff 的比较单元。"""
    return [tok.lower() for tok in tokenize(text)]


def sha256_text(text: str) -> str:
    """对 UTF-8 文本计算 SHA-256 十六进制摘要。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（插入/删除/替换代价均为 1）。"""
    a = list(str(left))
    b = list(str(right))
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
    return previous[len(b)]


def normalized_similarity(left: str, right: str) -> float:
    """基于编辑距离的归一化相似度，取值 [0, 1]。"""
    a, b = str(left), str(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def lcs_matrix(a: Sequence[str], b: Sequence[str]) -> list[list[int]]:
    """最长公共子序列动态规划表，尺寸 (len(a)+1) x (len(b)+1)。"""
    n, m = len(a), len(b)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        ai = a[i - 1]
        row = table[i]
        prev = table[i - 1]
        for j in range(1, m + 1):
            if ai == b[j - 1]:
                row[j] = prev[j - 1] + 1
            else:
                row[j] = prev[j] if prev[j] >= row[j - 1] else row[j - 1]
    return table


def lcs_length(a: Sequence[str], b: Sequence[str]) -> int:
    """返回两序列的 LCS 长度（经典参考值可用于自测校准）。"""
    return lcs_matrix(a, b)[len(a)][len(b)]


def lcs_backtrack(a: Sequence[str], b: Sequence[str],
                  table: Sequence[Sequence[int]]) -> list[list[str]]:
    """从 LCS 表回溯出 equal/delete/insert 操作序列。

    删除（delete）表示 v1 有而 v2 无；插入（insert）表示 v2 新增；
    equal 表示两版共有的词元。回溯顺序保证操作序列可精确重放 v2。
    """
    ops: list[list[str]] = []
    i, j = len(a), len(b)
    while i > 0 or j > 0:
        if i > 0 and j > 0 and a[i - 1] == b[j - 1]:
            ops.append(["equal", a[i - 1]])
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or table[i][j - 1] >= table[i - 1][j]):
            ops.append(["insert", b[j - 1]])
            j -= 1
        else:
            ops.append(["delete", a[i - 1]])
            i -= 1
    ops.reverse()
    return ops


def lcs_diff_ops(a: Sequence[str], b: Sequence[str]) -> list[list[str]]:
    """对两个词元序列做 LCS diff，返回 ``[[op, token], ...]``。"""
    return lcs_backtrack(a, b, lcs_matrix(a, b))


def diff_replay(ops: Sequence[Sequence[str]],
                source: Sequence[str]) -> list[str]:
    """从源序列重放 diff 操作，返回目标序列（用于校验 ops 的正确性）。

    equal 消耗源指针并输出；delete 仅消耗源指针；insert 直接输出新词元。
    若 ops 来自正确的 LCS 回溯，结果应恒等于 v2 词元序列。
    """
    out: list[str] = []
    pointer = 0
    for op, token in ops:
        if op == "equal":
            if pointer >= len(source) or source[pointer] != token:
                raise PdfBuildError("diff 重放失败：equal 词元与源序列不一致")
            out.append(token)
            pointer += 1
        elif op == "delete":
            if pointer >= len(source) or source[pointer] != token:
                raise PdfBuildError("diff 重放失败：delete 词元与源序列不一致")
            pointer += 1
        elif op == "insert":
            out.append(token)
        else:
            raise PdfBuildError(f"未知 diff 操作 {op!r}")
    if pointer != len(source):
        raise PdfBuildError("diff 重放失败：源序列未被完全消费")
    return out


def render_diff_text(ops: Sequence[Sequence[str]]) -> str:
    """把词元级 diff 渲染为带 +/-/空格 前缀的可读文本（连续同 op 合并一行）。"""
    lines: list[str] = []
    group_op = ""
    group_tokens: list[str] = []
    prefix = {"insert": "+", "delete": "-", "equal": " "}
    for op, token in ops:
        if op != group_op and group_tokens:
            lines.append(f"{prefix[group_op]} {' '.join(group_tokens)}")
            group_tokens = []
        group_op = op
        group_tokens.append(token)
    if group_tokens:
        lines.append(f"{prefix[group_op]} {' '.join(group_tokens)}")
    return "\n".join(lines)


def section_diff(v1_text: str, v2_text: str, section_key: str) -> SectionDiff:
    """逐章节文本 diff：对 v1/v2 词元序列做 LCS 比对并统计变更量。

    change_ratio = (added + removed) / (added + removed + 2 * unchanged)，
    即改动词元占「全部对齐单元」的比例，取值 [0, 1]。
    """
    a = normalize_tokens(v1_text)
    b = normalize_tokens(v2_text)
    ops = lcs_diff_ops(a, b)
    added = sum(1 for op, _ in ops if op == "insert")
    removed = sum(1 for op, _ in ops if op == "delete")
    unchanged = sum(1 for op, _ in ops if op == "equal")
    denominator = added + removed + 2 * unchanged
    ratio = (added + removed) / denominator if denominator else 0.0
    return SectionDiff(
        section_key=section_key,
        ops=ops,
        added=added,
        removed=removed,
        unchanged=unchanged,
        change_ratio=round(ratio, 6),
        v1_tokens=len(a),
        v2_tokens=len(b),
    )


def diff_all_sections(sections: Sequence[Section]) -> dict[str, SectionDiff]:
    """对所有章节逐一计算 diff，返回 {section_key: SectionDiff}。"""
    return {sec.key: section_diff(sec.v1_text, sec.v2_text, sec.key)
            for sec in sections}


def verify_diff_replay(diff: SectionDiff, v1_text: str,
                       v2_text: str) -> bool:
    """用 diff ops 从 v1 重放，校验是否精确得到 v2（LCS 正确性验证）。"""
    try:
        rebuilt = diff_replay(diff.ops, normalize_tokens(v1_text))
    except PdfBuildError:
        return False
    return rebuilt == normalize_tokens(v2_text)


def compute_diff_statistics(diffs: Mapping[str, SectionDiff]) -> dict[str, Any]:
    """汇总各章节 diff 的统计量（改动章节数、增删总数、比例分布）。"""
    values = list(diffs.values())
    if not values:
        return {
            "section_count": 0, "changed_sections": 0,
            "total_added": 0, "total_removed": 0, "total_unchanged": 0,
            "mean_change_ratio": 0.0, "max_change_ratio": 0.0,
        }
    ratios = [d.change_ratio for d in values]
    return {
        "section_count": len(values),
        "changed_sections": sum(1 for d in values if d.has_changes),
        "total_added": sum(d.added for d in values),
        "total_removed": sum(d.removed for d in values),
        "total_unchanged": sum(d.unchanged for d in values),
        "mean_change_ratio": round(sum(ratios) / len(ratios), 6),
        "max_change_ratio": round(max(ratios), 6),
    }


def fingerprint_text(text: str, label: str) -> Fingerprint:
    """对单段文本计算 SHA-256 / 词元指纹。"""
    tokens = normalize_tokens(text)
    return Fingerprint(
        label=label,
        sha256=sha256_text(text),
        char_count=len(text),
        token_count=len(tokens),
        token_sha256=sha256_text("\x1f".join(tokens)),
        section_count=1,
        per_section={label: sha256_text(text)},
    )


def fingerprint_sections(sections: Sequence[Section], label: str,
                         *, version: int = 2) -> Fingerprint:
    """对一组章节的某一版本计算整体 + 逐章节指纹，用于修订前后比对。"""
    if version not in (1, 2):
        raise ValueError("version 只能是 1 或 2")
    per_section: dict[str, str] = {}
    parts: list[str] = []
    for sec in sections:
        body = sec.v1_text if version == 1 else sec.v2_text
        per_section[sec.key] = sha256_text(body)
        parts.append(sec.key + "\x1e" + body)
    full = "\x1f".join(parts)
    tokens = normalize_tokens(full)
    return Fingerprint(
        label=label,
        sha256=sha256_text(full),
        char_count=len(full),
        token_count=len(tokens),
        token_sha256=sha256_text("\x1f".join(tokens)),
        section_count=len(sections),
        per_section=per_section,
    )


# ---------------------------------------------------------------------------
# 4. 意见绑定、闭环、章节结构与五要素的真实计算
# ---------------------------------------------------------------------------


def parse_date(value: Any) -> date:
    """解析 ISO / 斜杠 / 中文 三种日期写法为 date，非法即抛 ValueError。"""
    raw = str(value).strip()
    for pattern in (ISO_DATE_RE, SLASH_DATE_RE, CN_DATE_RE):
        match = pattern.match(raw)
        if match:
            year, month, day = (int(match.group(1)), int(match.group(2)),
                               int(match.group(3)))
            try:
                return date(year, month, day)
            except ValueError as exc:
                raise ValueError(f"非法日期字段 {raw!r}") from exc
    raise ValueError(f"无法解析日期字段 {raw!r}")


def validate_revision_meta(meta: Mapping[str, Any]) -> dict[str, Any]:
    """校验版本元信息：版本号格式、评审/修订日期先后、评审人非空。"""
    issues: list[str] = []
    v_from = str(meta.get("version_from", ""))
    v_to = str(meta.get("version_to", ""))
    if not VERSION_RE.match(v_from):
        issues.append("version_from 不符合版本号格式")
    if not VERSION_RE.match(v_to):
        issues.append("version_to 不符合版本号格式")
    if v_from == v_to and v_from:
        issues.append("修订前后版本号相同，未体现版本演进")
    for field in ("reviewer", "supervisor", "meeting_ref"):
        if not str(meta.get(field, "")).strip():
            issues.append(f"revision_meta.{field} 为空")
    review_day = None
    revision_day = None
    for field, holder in (("review_date", "review"), ("revision_date", "revision")):
        raw = str(meta.get(field, "")).strip()
        try:
            parsed = parse_date(raw)
        except ValueError:
            issues.append(f"revision_meta.{field} 不是合法日期：{raw!r}")
            continue
        if holder == "review":
            review_day = parsed
        else:
            revision_day = parsed
    if review_day and revision_day and revision_day < review_day:
        issues.append("修订日期早于评审日期，时序不自洽")
    return {
        "version_from": v_from,
        "version_to": v_to,
        "review_day": review_day.isoformat() if review_day else "",
        "revision_day": revision_day.isoformat() if revision_day else "",
        "issues": issues,
        "ok": not issues,
    }


def build_change_index(changes: Sequence[ChangeItem]) -> dict[str, ChangeItem]:
    """构建意见索引；重复 id 或非法 id 视为绑定错误。"""
    index: dict[str, ChangeItem] = {}
    for change in changes:
        cid = change.identity
        if not CHANGE_ID_RE.match(cid):
            raise ChangeBindingError(f"非法 change_id：{cid!r}")
        if cid in index:
            raise ChangeBindingError(f"重复 change_id：{cid!r}")
        index[cid] = change
    return index


def build_decision_index(decisions: Sequence[RevisionDecision],
                         change_index: Mapping[str, ChangeItem] | None = None
                         ) -> dict[str, RevisionDecision]:
    """构建决策索引；重复决策或指向不存在意见的孤儿决策均报错。"""
    index: dict[str, RevisionDecision] = {}
    for decision in decisions:
        cid = decision.identity
        if cid in index:
            raise ChangeBindingError(f"同一意见存在重复决策：{cid!r}")
        if change_index is not None and cid not in change_index:
            raise ChangeBindingError(f"决策指向不存在的意见：{cid!r}")
        index[cid] = decision
    return index


def detect_unresponded(changes: Sequence[ChangeItem],
                       decision_index: Mapping[str, RevisionDecision]
                       ) -> list[str]:
    """未回应意见检测：列出所有未出现在决策表中的 change_id。"""
    return [c.identity for c in changes if c.identity not in decision_index]


def classify_change(change: ChangeItem) -> str:
    """把意见归为 required / suggested 两类，供闭环统计使用。"""
    return "required" if change.is_required else "suggested"


def validate_rationale(decision: RevisionDecision,
                       change: ChangeItem) -> list[str]:
    """校验回应理由：动作合法、理由达标、证据引用格式合法、动作自洽。"""
    issues: list[str] = []
    if decision.action not in DECISION_ACTIONS:
        issues.append(f"非法动作 {decision.action!r}")
    if not decision.rationale.strip():
        issues.append("回应理由为空")
    elif len(decision.rationale.strip()) < MIN_RATIONALE_CHARS:
        issues.append("回应理由过短，未达到可追溯要求")
    if decision.evidence_ref and not EVIDENCE_REF_RE.match(decision.evidence_ref):
        issues.append("证据引用含非法字符")
    if change.is_required and decision.action in {"discuss", "defer"}:
        issues.append("必须改项不得以讨论/暂缓代替明确采纳或不采纳")
    if change.is_required and decision.action == "reject" \
            and not decision.evidence_ref.strip():
        issues.append("不采纳必须改项须给出证据引用")
    return issues


def bind_decisions(changes: Sequence[ChangeItem],
                   decisions: Sequence[RevisionDecision],
                   sections: Sequence[Section],
                   diff_map: Mapping[str, SectionDiff],
                   change_index: Mapping[str, ChangeItem] | None = None
                   ) -> list[ChangeBinding]:
    """评审意见逐条回应绑定（011 核心之一）。

    每条意见绑定到唯一决策，校验理由、绑定章节是否存在、该章节
    v1→v2 是否有真实 diff，据此判定闭环状态并列出全部问题。
    """
    if change_index is None:
        change_index = build_change_index(changes)
    decision_index = build_decision_index(decisions, change_index)
    section_keys = {s.key for s in sections}
    bindings: list[ChangeBinding] = []
    for change in changes:
        cid = change.identity
        decision = decision_index.get(cid)
        binding = ChangeBinding(change_id=cid, category=change.category)
        if decision is None:
            binding.issues.append("意见缺少对应回应决策")
            binding.closure_status = CLOSURE_UNRESPONDED
            bindings.append(binding)
            continue
        binding.action = decision.action
        binding.is_responded = True
        binding.bound_section = decision.bound_section
        binding.rationale_ok = decision.has_rationale
        binding.issues.extend(validate_rationale(decision, change))
        if decision.bound_section not in section_keys:
            binding.issues.append(
                f"绑定章节 {decision.bound_section!r} 不在章节表中")
        elif diff_map.get(decision.bound_section) is not None:
            binding.section_changed = diff_map[decision.bound_section].has_changes
        if change.is_required:
            adopted_with_change = (decision.action == ADOPT_ACTION
                                   and binding.section_changed)
            justified_non_adopt = (decision.action != ADOPT_ACTION
                                   and bool(decision.evidence_ref.strip())
                                   and binding.rationale_ok)
            closed = (binding.rationale_ok
                      and not [x for x in binding.issues]
                      and decision.bound_section in section_keys
                      and (adopted_with_change or justified_non_adopt))
        else:
            closed = (binding.rationale_ok
                      and not [x for x in binding.issues]
                      and decision.action in DECISION_ACTIONS)
        binding.closure_status = CLOSURE_CLOSED if closed else CLOSURE_OPEN
        bindings.append(binding)
    return bindings


def compute_closure(bindings: Sequence[ChangeBinding]) -> dict[str, Any]:
    """汇总闭环状态：必须改项闭环率、建议改项理由覆盖、未回应清单。"""
    required = [b for b in bindings if b.category == REQUIRED_CATEGORY]
    suggested = [b for b in bindings if b.category != REQUIRED_CATEGORY]
    closed_required = [b for b in required if b.is_closed]
    suggested_ok = [b for b in suggested
                    if b.is_responded and b.rationale_ok and b.action in DECISION_ACTIONS]
    unresponded = [b.change_id for b in bindings if not b.is_responded]
    rate = len(closed_required) / len(required) if required else 0.0
    return {
        "required_total": len(required),
        "required_closed": len(closed_required),
        "required_closure_rate": round(rate, 6),
        "all_required_closed": bool(required) and len(closed_required) == len(required),
        "suggested_total": len(suggested),
        "suggested_with_rationale": len(suggested_ok),
        "all_suggested_have_decision": len(suggested_ok) == len(suggested),
        "unresponded_change_ids": unresponded,
        "unresponded_count": len(unresponded),
        "open_change_ids": [b.change_id for b in bindings
                            if b.closure_status != CLOSURE_CLOSED],
    }


def validate_section_structure(sections: Sequence[Section],
                               section_order: Sequence[str]) -> dict[str, Any]:
    """章节结构校验：必需章节齐全、顺序一致、顺序声明完整、长度达标、无重复。"""
    issues: list[str] = []
    keys = [s.key for s in sections]
    declared = list(section_order)
    missing = [k for k in SECTION_ORDER if k not in keys]
    if missing:
        issues.append(f"缺少必需章节：{missing}")
    missing_declared = [k for k in SECTION_ORDER if k not in declared]
    if missing_declared:
        issues.append(f"section_order 未声明必需章节：{missing_declared}")
    if len(keys) != len(set(keys)):
        issues.append("章节键存在重复")
    order_ok = keys == declared and bool(declared)
    if not order_ok:
        issues.append("章节实际顺序与 section_order 声明不一致")
    short = [s.key for s in sections
             if len(normalize_whitespace(s.v2_text)) < MIN_SECTION_CHARS]
    if short:
        issues.append(f"v2 章节正文过短：{short}")
    empty = [s.key for s in sections if not s.v2_text.strip()]
    if empty:
        issues.append(f"v2 章节正文为空：{empty}")
    return {
        "keys": keys,
        "declared_order": declared,
        "missing_sections": missing,
        "missing_declared": missing_declared,
        "order_ok": order_ok,
        "short_sections": short,
        "empty_sections": empty,
        "issues": issues,
        "ok": not issues,
    }


def validate_five_elements(sections: Sequence[Section]) -> dict[str, Any]:
    """五要素校验：逐要素核对关联章节存在且全文命中对应关键词。"""
    full_text = " ".join(s.v2_text for s in sections)
    section_map = {s.key: s for s in sections}
    details: dict[str, Any] = {}
    for key, name, linked, keywords in FIVE_ELEMENTS:
        structure_ok = all(k in section_map
                           and bool(section_map[k].v2_text.strip())
                           for k in linked)
        hits = [word for word in keywords if word in full_text]
        present = bool(structure_ok and hits)
        details[key] = {
            "name": name,
            "linked_sections": list(linked),
            "structure_ok": structure_ok,
            "keyword_hits": hits,
            "present": present,
        }
    present_count = sum(1 for d in details.values() if d["present"])
    return {
        "details": details,
        "present_count": present_count,
        "total": len(FIVE_ELEMENTS),
        "all_present": present_count == len(FIVE_ELEMENTS),
    }


def validate_method_argument(data: "ProposalRevision") -> dict[str, Any]:
    """校验方法论证：非空、长度达标、且与 v2 方法章节存在词元重叠。"""
    issues: list[str] = []
    argument = normalize_whitespace(data.method_argument)
    if len(argument) < MIN_METHOD_ARGUMENT_CHARS:
        issues.append("方法论证文字过短或为空")
    methods = data.section_map.get("methods")
    overlap = 0
    jaccard = 0.0
    if methods:
        arg_tokens = set(normalize_tokens(argument))
        method_tokens = set(normalize_tokens(methods.v2_text))
        overlap = len(arg_tokens & method_tokens)
        union = len(arg_tokens | method_tokens)
        jaccard = overlap / union if union else 0.0
        if overlap == 0:
            issues.append("方法论证与 v2 方法章节无词元重叠，疑似未落实")
    else:
        issues.append("缺少 methods 章节，无法核对方法论证")
    return {
        "argument_chars": len(argument),
        "token_overlap": overlap,
        "jaccard": round(jaccard, 6),
        "issues": issues,
        "ok": not issues,
    }


# ---------------------------------------------------------------------------
# 5. 最小但真正合法的 PDF 1.4 写入器（纯标准库，无 reportlab）
# ---------------------------------------------------------------------------


def _pdf_escape(text: str) -> str:
    """转义 PDF 字面字符串中的 ( ) \\ 与控制字符。"""
    out: list[str] = []
    for ch in text:
        if ch in "()\\":
            out.append("\\" + ch)
        elif 32 <= ord(ch) <= 126:
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def _pdf_line_style(line: str) -> tuple[str, str]:
    """按行首标记决定字体：标题用 Helvetica-Bold(F2)，正文用 Helvetica(F1)。"""
    for marker in (PDF_HEADER_MARKER, PDF_BOLD_MARKER):
        if line.startswith(marker):
            return "F2", line[len(marker):]
    return "F1", line


def _pdf_content_stream(page_lines: Sequence[str], font_size: int,
                        leading: int) -> str:
    """生成一页的内容流：BT/ET + Tf/Tm/TL + Tj/' 逐行排版。"""
    parts = [
        "BT",
        f"/F1 {font_size} Tf",
        f"{leading} TL",
        f"1 0 0 1 {PDF_MARGIN_X} {PDF_TOP_Y} Tm",
    ]
    current_font = "F1"
    first = True
    for raw_line in page_lines:
        font, text = _pdf_line_style(raw_line)
        safe = _pdf_escape(text if text else " ")
        if font != current_font:
            parts.append(f"/{font} {font_size} Tf")
            current_font = font
        if first:
            parts.append(f"({safe}) Tj")
            first = False
        else:
            parts.append(f"({safe}) '")
    parts.append("ET")
    return "\n".join(parts)


def _pdf_date_string(creation_date: str) -> str:
    """生成 PDF /CreationDate 所需的 D:YYYYMMDDHHmmSSZ 格式（UTC）。"""
    raw = str(creation_date).strip()
    parsed: datetime | None = None
    if raw:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
    if parsed is None:
        parsed = datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("D:%Y%m%d%H%M%SZ")


def build_pdf_14(title: str, paragraphs: Sequence[str], *, author: str = "",
                 creation_date: str = "", producer: str = PDF_PRODUCER,
                 font_size: int = PDF_FONT_SIZE, leading: int = PDF_LEADING,
                 lines_per_page: int = PDF_LINES_PER_PAGE,
                 page_width: int = PDF_PAGE_WIDTH,
                 page_height: int = PDF_PAGE_HEIGHT) -> bytes:
    """构造一个合法的 PDF 1.4 字节串。

    对象布局：1=Catalog, 2=Pages, 3=Font(Helvetica), 4=Font(Helvetica-Bold),
    5=Info，之后每页一对 (Page, Contents)。内容流经 ASCII 转写 + 折行 + 分页，
    写入精确 /Length 的内容流、逐对象 10 位偏移的 xref 表、trailer、
    startxref 与 %%EOF。所有对象体均为 Latin-1 可编码字节，偏移按真实字节计。
    """
    if lines_per_page < 1:
        raise PdfBuildError("每页行数必须为正整数")
    if font_size < 1 or leading < 1:
        raise PdfBuildError("字号与行距必须为正整数")

    raw_lines: list[str] = []
    for paragraph in paragraphs:
        for line in STREAM_LINE_SPLIT_RE.split(str(paragraph)):
            transcribed = ascii_transcribe(line) if line else " "
            for wrapped in wrap_text(transcribed, PDF_MAX_LINE_CHARS):
                raw_lines.append(wrapped)
    if not raw_lines:
        raw_lines = [" "]
    pages = [raw_lines[i:i + lines_per_page]
             for i in range(0, len(raw_lines), lines_per_page)]
    n_pages = len(pages)

    catalog_num, pages_num = 1, 2
    font_num, bold_font_num, info_num = 3, 4, 5
    page_nums: list[int] = []
    content_nums: list[int] = []
    nxt = 6
    for _ in range(n_pages):
        page_nums.append(nxt)
        nxt += 1
        content_nums.append(nxt)
        nxt += 1
    total_objs = nxt - 1

    parts: dict[int, str] = {}
    parts[catalog_num] = f"<< /Type /Catalog /Pages {pages_num} 0 R >>"
    kids = " ".join(f"{num} 0 R" for num in page_nums)
    parts[pages_num] = (f"<< /Type /Pages /Kids [{kids}] "
                        f"/Count {n_pages} >>")
    parts[font_num] = ("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                       "/Encoding /WinAnsiEncoding >>")
    parts[bold_font_num] = ("<< /Type /Font /Subtype /Type1 "
                            "/BaseFont /Helvetica-Bold "
                            "/Encoding /WinAnsiEncoding >>")
    safe_title = _pdf_escape(ascii_transcribe(title))
    safe_author = _pdf_escape(ascii_transcribe(author))
    safe_producer = _pdf_escape(ascii_transcribe(producer))
    parts[info_num] = (
        f"<< /Title ({safe_title}) /Author ({safe_author}) "
        f"/Producer ({safe_producer}) "
        f"/CreationDate ({_pdf_date_string(creation_date)}) >>"
    )

    for index in range(n_pages):
        pnum, cnum = page_nums[index], content_nums[index]
        parts[pnum] = (
            f"<< /Type /Page /Parent {pages_num} 0 R "
            f"/MediaBox [0 0 {page_width} {page_height}] "
            f"/Resources << /Font << /F1 {font_num} 0 R "
            f"/F2 {bold_font_num} 0 R >> >> "
            f"/Contents {cnum} 0 R >>"
        )
        stream = _pdf_content_stream(pages[index], font_size, leading)
        length = len(stream.encode("latin-1", "replace"))
        parts[cnum] = f"<< /Length {length} >>\nstream\n{stream}\nendstream"

    out = bytearray()
    out += b"%PDF-1.4\n"
    # PDF 规范建议的二进制标记注释：声明文件可含超 ASCII 字节，且不影响 xref 偏移。
    out += b"%\xe2\xe3\xcf\xd3\n"
    offsets: dict[int, int] = {}
    for num in range(1, total_objs + 1):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n{parts[num]}\nendobj\n".encode("latin-1", "replace")
    xref_pos = len(out)
    out += f"xref\n0 {total_objs + 1}\n".encode("latin-1")
    out += b"0000000000 65535 f \n"
    for num in range(1, total_objs + 1):
        out += f"{offsets[num]:010d} 00000 n \n".encode("latin-1")
    out += (
        f"trailer\n<< /Size {total_objs + 1} /Root {catalog_num} 0 R "
        f"/Info {info_num} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("latin-1")
    return bytes(out)


def validate_pdf_bytes(data: bytes) -> dict[str, Any]:
    """对 PDF 字节做严格结构断言（供 self_test 与 acceptance 使用）。

    除文件头/尾、对象类型外，还逐条校验 xref 中每个对象的 10 位偏移是否
    精确指向 ``N 0 obj``，以及每个 /Length 是否等于对应 stream 的真实字节数。
    """
    checks: dict[str, Any] = {}
    checks["nonempty"] = len(data) > 0
    checks["starts_with_pdf_14"] = data.startswith(b"%PDF-1.4")
    checks["has_catalog"] = b"/Type /Catalog" in data
    checks["has_pages"] = b"/Type /Pages" in data
    checks["has_font_helvetica"] = b"/BaseFont /Helvetica" in data
    checks["has_font_bold"] = b"/BaseFont /Helvetica-Bold" in data
    checks["has_page_objects"] = b"/Type /Page " in data
    checks["has_content_stream"] = (b"stream\n" in data
                                    and b"BT" in data and b"ET" in data)
    checks["has_text_operators"] = b" Tj" in data or b") '" in data
    checks["has_info"] = b"/Type /Info" in data or b"/Producer" in data
    checks["has_xref"] = b"\nxref\n" in data
    checks["has_trailer"] = b"\ntrailer\n" in data
    checks["has_startxref"] = b"\nstartxref\n" in data
    checks["has_eof"] = data.rstrip().endswith(b"%%EOF")

    sx = data.rfind(b"startxref")
    startxref_ok = False
    if sx != -1:
        tail = data[sx + len(b"startxref"):].strip()
        tokens = tail.split()
        if tokens:
            try:
                declared = int(tokens[0])
                startxref_ok = data[declared:declared + 4] == b"xref"
            except ValueError:
                startxref_ok = False
    checks["startxref_offset_valid"] = startxref_ok

    header = re.search(rb"xref\n0 (\d+)\n", data)
    object_count = 0
    xref_entries_ok = False
    object_offsets_ok = False
    if header:
        count = int(header.group(1))
        object_count = count - 1
        base = header.end()
        entries = data[base:base + count * 20]
        if len(entries) == count * 20:
            xref_entries_ok = True
            all_ok = True
            for i in range(count):
                entry = entries[i * 20:(i + 1) * 20]
                if i == 0:
                    if not entry.startswith(b"0000000000 65535 f"):
                        all_ok = False
                    continue
                if not entry.endswith(b" n \n"):
                    all_ok = False
                    continue
                try:
                    offset = int(entry[:10])
                except ValueError:
                    all_ok = False
                    continue
                marker = f"{i} 0 obj".encode("ascii")
                if data[offset:offset + len(marker)] != marker:
                    all_ok = False
            object_offsets_ok = all_ok
    checks["xref_entries_valid"] = xref_entries_ok
    checks["object_offsets_valid"] = object_offsets_ok
    checks["object_count"] = object_count

    length_ok = True
    stream_count = 0
    for match in re.finditer(rb"/Length (\d+) >>\nstream\n", data):
        declared = int(match.group(1))
        start = match.end()
        segment = data[start:start + declared]
        tail = data[start + declared:start + declared + 10]
        stream_count += 1
        if len(segment) != declared or not tail.startswith(b"\nendstream"):
            length_ok = False
    checks["length_fields_consistent"] = length_ok and stream_count > 0
    checks["stream_count"] = stream_count

    count_match = re.search(rb"/Count (\d+)", data)
    page_declared = int(count_match.group(1)) if count_match else -1
    checks["page_count_matches_streams"] = page_declared == stream_count
    checks["page_count_declared"] = page_declared

    endobj_count = data.count(b"\nendobj\n")
    checks["endobj_count"] = endobj_count
    checks["endobj_count_matches"] = endobj_count == object_count

    bool_keys = [key for key, value in checks.items()
                 if isinstance(value, bool)]
    checks["all_ok"] = all(checks[key] for key in bool_keys)
    return checks


def render_pdf_document(title: str, paragraphs: Sequence[str], *,
                        author: str = "", creation_date: str = "") -> bytes:
    """生成 PDF 1.4 字节并立即做字节级自检；自检不过即抛 PdfBuildError。"""
    payload = build_pdf_14(title, paragraphs, author=author,
                           creation_date=creation_date)
    checks = validate_pdf_bytes(payload)
    if not checks["all_ok"]:
        failed = [k for k, v in checks.items()
                  if isinstance(v, bool) and not v]
        raise PdfBuildError("PDF 1.4 自检未通过：" + ", ".join(failed))
    return payload


# ---------------------------------------------------------------------------
# 6. 输入装载（缺输入由框架抛 EvidenceError 阻塞，绝不兜底造假数据）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可被 config.json / ctx.config_value 覆盖的方法学参数。"""
    return {
        "min_rationale_chars": int(ctx.config_value(
            "min_rationale_chars", MIN_RATIONALE_CHARS)),
        "min_section_chars": int(ctx.config_value(
            "min_section_chars", MIN_SECTION_CHARS)),
        "pdf_font_size": int(ctx.config_value("pdf_font_size", PDF_FONT_SIZE)),
        "pdf_leading": int(ctx.config_value("pdf_leading", PDF_LEADING)),
        "pdf_lines_per_page": int(ctx.config_value(
            "pdf_lines_per_page", PDF_LINES_PER_PAGE)),
        "reference_date": str(ctx.config_value(
            "reference_date", DEFAULT_REFERENCE_DATE)),
        "diff_context": int(ctx.config_value(
            "diff_context", DEFAULT_DIFF_CONTEXT)),
    }


def coerce_change(item: Any, index: int, *,
                  expected_categories: frozenset[str]) -> ChangeItem:
    """把一条原始意见解析为 ChangeItem，并做字段级 schema 校验。"""
    if not isinstance(item, Mapping):
        raise RevisionSchemaError(f"意见第 {index} 条不是对象")
    change = ChangeItem.from_dict(item)
    if not CHANGE_ID_RE.match(change.identity):
        raise RevisionSchemaError(f"意见第 {index} 条 change_id 非法")
    if change.category not in expected_categories:
        raise RevisionSchemaError(
            f"意见 {change.identity} 的 category 应为 "
            f"{sorted(expected_categories)}，实际 {change.category!r}")
    if change.severity not in SEVERITIES:
        raise RevisionSchemaError(f"意见 {change.identity} 严重度非法")
    if len(normalize_whitespace(change.description)) < MIN_CHANGE_DESCRIPTION_CHARS:
        raise RevisionSchemaError(f"意见 {change.identity} 描述过短")
    if change.section and change.section not in SECTION_ORDER:
        raise RevisionSchemaError(
            f"意见 {change.identity} 指向未知章节 {change.section!r}")
    return change


def coerce_decision(item: Any, index: int) -> RevisionDecision:
    """把一条原始决策解析为 RevisionDecision 并校验动作枚举。"""
    if not isinstance(item, Mapping):
        raise RevisionSchemaError(f"决策第 {index} 条不是对象")
    decision = RevisionDecision.from_dict(item)
    if not CHANGE_ID_RE.match(decision.identity):
        raise RevisionSchemaError(f"决策第 {index} 条 change_id 非法")
    if decision.action not in DECISION_ACTIONS:
        raise RevisionSchemaError(
            f"决策 {decision.identity} 动作 {decision.action!r} 非法")
    return decision


def coerce_sections(v1: Any, v2: Any,
                    order: Any) -> tuple[list[Section], list[str]]:
    """按声明顺序组装章节对象；缺章节即抛错，不补空内容。"""
    if not isinstance(v1, Mapping) or not isinstance(v2, Mapping):
        raise RevisionSchemaError("v1_sections / v2_sections 必须是对象")
    declared = [str(x) for x in order] if isinstance(order, (list, tuple)) \
        else list(SECTION_ORDER)
    if not declared:
        declared = list(SECTION_ORDER)
    sections: list[Section] = []
    for index, key in enumerate(declared):
        if key not in v1 or key not in v2:
            raise RevisionSchemaError(f"章节 {key!r} 在 v1 或 v2 中缺失")
        sections.append(Section(
            key=key,
            title=SECTION_TITLES.get(key, key),
            v1_text=str(v1[key]),
            v2_text=str(v2[key]),
            order=index,
        ))
    return sections, declared


def load_payload(ctx: Any) -> ProposalRevision:
    """装载 011_input.json，构造完整数据集；自检模式校验合成声明。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(raw, Mapping):
        raise RevisionSchemaError("011_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if not bool(raw.get("synthetic")):
            raise RevisionSchemaError("自检材料必须标注 synthetic=true")
        notice = str(raw.get("notice", ""))
        if "SYNTHETIC" not in notice.upper():
            raise RevisionSchemaError("自检材料缺少 SYNTHETIC 声明")

    project_title = normalize_whitespace(str(raw.get("project_title", "")))
    research_question = normalize_whitespace(str(raw.get("research_question", "")))
    if len(project_title) < MIN_PROJECT_TITLE_CHARS:
        raise RevisionSchemaError("project_title 过短或为空")
    if not research_question:
        raise RevisionSchemaError("research_question 为空")

    revision_meta = dict(raw.get("revision_meta", {}))
    sections, declared = coerce_sections(
        raw.get("v1_sections", {}), raw.get("v2_sections", {}),
        raw.get("section_order", []))
    if not sections:
        raise RevisionSchemaError("章节列表为空")

    raw_required = raw.get("required_changes", [])
    raw_suggested = raw.get("suggested_changes", [])
    raw_decisions = raw.get("decisions", [])
    if not isinstance(raw_required, list) or not isinstance(raw_suggested, list) \
            or not isinstance(raw_decisions, list):
        raise RevisionSchemaError("意见与决策必须是数组")
    required = [coerce_change(x, i, expected_categories=frozenset({REQUIRED_CATEGORY}))
                for i, x in enumerate(raw_required)]
    suggested = [coerce_change(x, i,
                               expected_categories=frozenset({"should", "discuss"}))
                 for i, x in enumerate(raw_suggested)]
    decisions = [coerce_decision(x, i) for i, x in enumerate(raw_decisions)]
    if not required:
        raise RevisionSchemaError("无必须改意见，无法核验 100% 闭环")

    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_REAL
    data = ProposalRevision(
        project_title=project_title,
        research_question=research_question,
        revision_meta=revision_meta,
        section_order=declared,
        sections=sections,
        required_changes=required,
        suggested_changes=suggested,
        decisions=decisions,
        method_argument=str(raw.get("method_argument", "")),
        data_origin=origin,
        notice=str(raw.get("notice", "")),
    )
    data.config = effective_config(ctx)
    return data


# ---------------------------------------------------------------------------
# 7. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def build_bundle(data: ProposalRevision, bindings: Sequence[ChangeBinding],
                 closure: Mapping[str, Any],
                 diff_map: Mapping[str, SectionDiff],
                 diff_stats: Mapping[str, Any],
                 v1_fp: Fingerprint, v2_fp: Fingerprint, arg_fp: Fingerprint,
                 structure: Mapping[str, Any], five: Mapping[str, Any],
                 method_check: Mapping[str, Any], meta_check: Mapping[str, Any],
                 pdf_check: Mapping[str, Any]) -> dict[str, Any]:
    """把一次运行的全部真实计算结果打包，供各渲染器共用。"""
    return {
        "data": data,
        "bindings": list(bindings),
        "closure": dict(closure),
        "diff_map": dict(diff_map),
        "diff_statistics": dict(diff_stats),
        "v1_fingerprint": v1_fp,
        "v2_fingerprint": v2_fp,
        "argument_fingerprint": arg_fp,
        "structure": dict(structure),
        "five_elements": dict(five),
        "method_argument_check": dict(method_check),
        "meta_check": dict(meta_check),
        "pdf_checks": dict(pdf_check),
        "unresponded": list(closure.get("unresponded_change_ids", [])),
    }


def render_binding_rows(bindings: Sequence[ChangeBinding],
                        change_index: Mapping[str, ChangeItem]
                        ) -> list[dict[str, Any]]:
    """评审意见逐条绑定明细 CSV 行。"""
    rows: list[dict[str, Any]] = []
    for binding in bindings:
        change = change_index.get(binding.change_id)
        rows.append({
            "change_id": binding.change_id,
            "category": binding.category,
            "severity": change.severity if change else "",
            "section": change.section if change else "",
            "action": binding.action,
            "is_responded": int(binding.is_responded),
            "rationale_ok": int(binding.rationale_ok),
            "bound_section": binding.bound_section,
            "section_changed": int(binding.section_changed),
            "closure_status": binding.closure_status,
            "issue_count": binding.issue_count,
        })
    return rows


def render_diff_op_rows(diff_map: Mapping[str, SectionDiff]
                        ) -> list[dict[str, Any]]:
    """逐章节逐操作 diff 明细 CSV 行（可据此复算变更量）。"""
    rows: list[dict[str, Any]] = []
    for key in sorted(diff_map):
        diff = diff_map[key]
        for index, (op, token) in enumerate(diff.ops):
            rows.append({
                "section_key": key,
                "op_index": index,
                "op": op,
                "text": token,
            })
    return rows


def render_closure_rows(bindings: Sequence[ChangeBinding]
                        ) -> list[dict[str, Any]]:
    """闭环状态明细 CSV 行，含未闭环的具体原因。"""
    rows: list[dict[str, Any]] = []
    for binding in bindings:
        if binding.is_closed:
            reason = "all criteria satisfied"
        else:
            reason = "; ".join(binding.issues) or "open"
        rows.append({
            "change_id": binding.change_id,
            "category": binding.category,
            "action": binding.action,
            "closure_status": binding.closure_status,
            "reason": reason,
        })
    return rows


def render_dataset_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """主结构化 JSON：完整数据集 + 全部真实计算报告。"""
    data: ProposalRevision = bundle["data"]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "dataset": data.to_dict(),
        "bindings": [b.to_dict() for b in bundle["bindings"]],
        "closure": bundle["closure"],
        "diff_statistics": bundle["diff_statistics"],
        "structure": bundle["structure"],
        "five_elements": bundle["five_elements"],
        "method_argument_check": bundle["method_argument_check"],
        "meta_check": bundle["meta_check"],
    }


def render_diff_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """逐章节 diff 的结构化 JSON + 可读 diff 文本。"""
    diff_map: Mapping[str, SectionDiff] = bundle["diff_map"]
    return {
        "algorithm": "longest common subsequence over normalized tokens",
        "statistics": bundle["diff_statistics"],
        "sections": {key: diff_map[key].to_dict() for key in sorted(diff_map)},
        "readable": {key: render_diff_text(diff_map[key].ops)
                     for key in sorted(diff_map)},
    }


def render_fingerprint_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """修订前后指纹 JSON：整体与逐章节 SHA-256 对照。"""
    v1: Fingerprint = bundle["v1_fingerprint"]
    v2: Fingerprint = bundle["v2_fingerprint"]
    changed = [key for key in sorted(v1.per_section)
               if v1.per_section.get(key) != v2.per_section.get(key)]
    return {
        "algorithm": "SHA-256 over UTF-8 text and normalized token streams",
        "v1": v1.to_dict(),
        "v2": v2.to_dict(),
        "method_argument": bundle["argument_fingerprint"].to_dict(),
        "v1_v2_distinct": v1.sha256 != v2.sha256,
        "changed_sections": changed,
        "changed_section_count": len(changed),
    }


def render_verification_payload(bundle: Mapping[str, Any],
                                config: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录：把校验层级、diff 可重放性、PDF 自检结果如实写出。"""
    data: ProposalRevision = bundle["data"]
    diff_map: Mapping[str, SectionDiff] = bundle["diff_map"]
    replay = {key: verify_diff_replay(diff_map[key],
                                      data.section_map[key].v1_text,
                                      data.section_map[key].v2_text)
              for key in sorted(diff_map)}
    return {
        "data_origin": data.data_origin,
        "notice": data.notice,
        "config": dict(config),
        "closure": bundle["closure"],
        "diff_replay_consistent": all(replay.values()),
        "diff_replay_per_section": replay,
        "pdf_checks": bundle["pdf_checks"],
        "meta_check": bundle["meta_check"],
        "structure_issues": bundle["structure"]["issues"],
        "five_elements_present": bundle["five_elements"]["present_count"],
        "self_test_total": len(cases),
        "self_test_passed": sum(1 for c in cases if c["passed"]),
        "statement": "章节文本差异由本地 LCS 复算，意见闭环由绑定表复算；"
                     "本地格式/结构校验不等于已通过人工评审",
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果 JSON。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_pdf_check_payload(checks: Mapping[str, Any]) -> dict[str, Any]:
    """PDF 1.4 字节级自检结果 JSON。"""
    payload = dict(checks)
    payload["note"] = ("对象表/内容流/xref 偏移/trailer/%%EOF 均由纯标准库构造；"
                       "object_offsets_valid 逐条核对了 xref 中每个对象的字节偏移")
    return payload


def render_pdf_lines(bundle: Mapping[str, Any],
                     checks: Sequence[Check] | None = None) -> list[str]:
    """生成 PDF 的文本行（含标题标记；中文由 ascii_transcribe 转写，.md 保留全文）。"""
    data: ProposalRevision = bundle["data"]
    lines: list[str] = []
    lines.append("# 011 Proposal Revision v2")
    lines.append(f"Project: {data.project_title}")
    lines.append(f"Research question: {data.research_question}")
    meta = data.revision_meta
    lines.append(f"Version: {meta.get('version_from', '')} -> "
                 f"{meta.get('version_to', '')}")
    lines.append(f"Review date: {meta.get('review_date', '')}  "
                 f"Revision date: {meta.get('revision_date', '')}")
    lines.append(f"Data origin: {data.data_origin}")
    lines.append(f"Notice: {data.notice}")
    lines.append(f"Acceptance: {spec_of(STEP_NUM).acceptance}")
    lines.append("")

    lines.append("## 1. Change response binding")
    for binding in bundle["bindings"]:
        lines.append(
            f"{binding.change_id} | {binding.category} | action={binding.action} "
            f"| responded={int(binding.is_responded)} "
            f"| rationale_ok={int(binding.rationale_ok)} "
            f"| section={binding.bound_section} "
            f"| changed={int(binding.section_changed)} "
            f"| status={binding.closure_status}")
    lines.append("")

    lines.append("## 2. Closure summary")
    closure = bundle["closure"]
    for key in ("required_total", "required_closed", "required_closure_rate",
                "all_required_closed", "suggested_total",
                "suggested_with_rationale", "unresponded_count"):
        lines.append(f"{key}: {closure.get(key)}")
    lines.append("")

    lines.append("## 3. Section diff statistics")
    stats = bundle["diff_statistics"]
    for key in sorted(stats):
        lines.append(f"{key}: {stats[key]}")
    for key in sorted(bundle["diff_map"]):
        diff = bundle["diff_map"][key]
        lines.append(f"{key} +{diff.added} -{diff.removed} "
                     f"={diff.unchanged} ratio={diff.change_ratio}")
    lines.append("")

    lines.append("## 4. Fingerprints")
    lines.append(f"v1 sha256: {bundle['v1_fingerprint'].sha256}")
    lines.append(f"v2 sha256: {bundle['v2_fingerprint'].sha256}")
    lines.append(f"distinct: {bundle['v1_fingerprint'].sha256 != bundle['v2_fingerprint'].sha256}")
    lines.append("")

    lines.append("## 5. Structure and five elements")
    lines.append(f"structure ok: {bundle['structure']['ok']}")
    lines.append(f"five elements: {bundle['five_elements']['present_count']}"
                 f"/{bundle['five_elements']['total']}")
    lines.append("")

    lines.append("## 6. v2 full text (Chinese kept in companion .md)")
    for section in data.sections:
        lines.append(f"## {section.key} | {section.title}")
        lines.append(section.v2_text)
    lines.append("")

    lines.append("## 7. Acceptance checks")
    for check in (checks or []):
        lines.append(f"{check.name}: {'PASS' if check.passed else 'FAIL'} | {check.detail}")
    return lines


def render_markdown(bundle: Mapping[str, Any],
                    checks: Sequence[Check]) -> str:
    """渲染 011_proposal_v2.md 全文：中文正文、逐条回应、diff、指纹、断言表。"""
    data: ProposalRevision = bundle["data"]
    meta = data.revision_meta
    lines: list[str] = []
    lines.append("# 011 开题报告 v2 · 修订与版本差异记录")
    lines.append("")
    lines.append(f"- 项目：{data.project_title}")
    lines.append(f"- 研究问题：{data.research_question}")
    lines.append(f"- 版本：{meta.get('version_from', '')} → {meta.get('version_to', '')}")
    lines.append(f"- 评审日期：{meta.get('review_date', '')}；"
                 f"修订日期：{meta.get('revision_date', '')}")
    lines.append(f"- 评审人 / 导师：{meta.get('reviewer', '')} / "
                 f"{meta.get('supervisor', '')}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{data.data_origin}")
    if data.notice:
        lines.append(f"- 数据声明：{data.notice}")
    lines.append("")
    lines.append("> 本文件由程序渲染。章节正文、评审意见、回应理由与方法论证均来自"
                 "输入材料；程序只做绑定、LCS 差异复算、指纹、结构校验与 PDF 构造，"
                 "不代写研究内容。本地结构校验不等于已通过人工评审。")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")

    lines.append("## 1. 评审意见逐条回应绑定")
    lines.append("")
    binding_rows = [[b.change_id, b.category, b.action,
                     "是" if b.is_responded else "否",
                     "是" if b.rationale_ok else "否",
                     b.bound_section,
                     "是" if b.section_changed else "否",
                     b.closure_status,
                     "; ".join(b.issues) or "无"]
                    for b in bundle["bindings"]]
    lines.append(io.markdown_table(
        ["意见", "类别", "动作", "已回应", "理由达标", "绑定章节",
         "章节有改动", "闭环状态", "问题"], binding_rows))
    lines.append("")

    lines.append("## 2. 闭环与未回应检测")
    lines.append("")
    closure = bundle["closure"]
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["必须改项总数", closure["required_total"]],
         ["必须改项已闭环", closure["required_closed"]],
         ["必须改项闭环率", closure["required_closure_rate"]],
         ["必须改项全闭环", "是" if closure["all_required_closed"] else "否"],
         ["建议改项总数", closure["suggested_total"]],
         ["建议改项有理由", closure["suggested_with_rationale"]],
         ["未回应意见数", closure["unresponded_count"]],
         ["未回应意见", ", ".join(closure["unresponded_change_ids"]) or "无"]],
    ))
    lines.append("")

    lines.append("## 3. 逐章节 LCS 文本差异")
    lines.append("")
    lines.append("差异按规范化词元做最长公共子序列比对；操作序列可从 v1 精确重放至 v2。")
    lines.append("")
    stat = bundle["diff_statistics"]
    lines.append(io.markdown_table(
        ["指标", "值"],
        [[k, stat[k]] for k in sorted(stat)]))
    lines.append("")
    diff_rows = []
    for key in sorted(bundle["diff_map"]):
        diff = bundle["diff_map"][key]
        diff_rows.append([key, diff.v1_tokens, diff.v2_tokens, diff.added,
                          diff.removed, diff.unchanged, diff.change_ratio])
    lines.append(io.markdown_table(
        ["章节", "v1 词元", "v2 词元", "新增", "删除", "未变", "变更比例"],
        diff_rows))
    lines.append("")

    lines.append("## 4. 修订前后指纹")
    lines.append("")
    v1 = bundle["v1_fingerprint"]
    v2 = bundle["v2_fingerprint"]
    lines.append(io.markdown_table(
        ["版本", "SHA-256", "字符数", "词元数", "章节数"],
        [["v1", v1.sha256, v1.char_count, v1.token_count, v1.section_count],
         ["v2", v2.sha256, v2.char_count, v2.token_count, v2.section_count]]))
    lines.append("")
    lines.append(f"- v1 / v2 指纹是否不同：{'是' if v1.sha256 != v2.sha256 else '否'}")
    lines.append(f"- 方法论证指纹：{bundle['argument_fingerprint'].sha256}")
    lines.append("")

    lines.append("## 5. 章节结构与五要素校验")
    lines.append("")
    struct = bundle["structure"]
    lines.append(f"- 章节顺序合法：{'是' if struct['order_ok'] else '否'}")
    lines.append(f"- 结构校验通过：{'是' if struct['ok'] else '否'}")
    lines.append(f"- 结构问题：{'; '.join(struct['issues']) or '无'}")
    five = bundle["five_elements"]
    lines.append(io.markdown_table(
        ["要素", "关联章节", "结构就绪", "命中关键词", "落实"],
        [[d["name"], ", ".join(d["linked_sections"]),
          "是" if d["structure_ok"] else "否",
          ", ".join(d["keyword_hits"]) or "无",
          "是" if d["present"] else "否"]
         for d in five["details"].values()]))
    lines.append("")

    lines.append("## 6. 开题报告 v2 全文（中文原文）")
    lines.append("")
    for section in data.sections:
        lines.append(f"### {section.order + 1}. {section.title}（{section.key}）")
        lines.append("")
        lines.append(section.v2_text)
        lines.append("")
    lines.append(f"**方法论证**：{data.method_argument}")
    lines.append("")

    lines.append("## 7. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    lines.append("")

    lines.append("## 8. PDF 1.4 产物说明")
    lines.append("")
    pdf_checks = bundle["pdf_checks"]
    lines.append("主产物 `011_proposal_v2.pdf` 由纯标准库对象表写入器生成："
                 "Catalog/Pages/Page/Contents/Font/Info 对象、内容流、精确字节偏移 xref、"
                 "trailer 与 %%EOF；中文正文以 ASCII 转写写入 PDF，完整中文见本 .md 全文。")
    lines.append("")
    lines.append(io.markdown_table(
        ["字节级自检项", "结果"],
        [[k, "通过" if v else "未通过"]
         for k, v in pdf_checks.items() if isinstance(v, bool)]))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 8. 内嵌确定性自测：覆盖本模块全部关键函数与已知参考值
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
    """不依赖任何外部文件或网络的确定性测试，含已知参考值断言。"""
    cases: list[dict[str, Any]] = []

    def fixture_sections() -> list[Section]:
        base = {
            "background": "研究背景与意义：现状梳理显示中文信息抽取的基础任务存在术语稀疏的困难，需要系统对照。",
            "objectives": "研究目标：本课题拟比较低资源条件下的适配路线，给出可复现的选型依据与适用条件。",
            "methods": "研究内容与方法：拟采用指令微调与检索增强两条技术路线，固定评测指标与公开基线。",
            "expected_results": "预期成果与创新：提出领域适配框架，形成可复用的评测流程并给出选型建议。",
            "timeline": "研究计划与进度：里程碑按第 1-2 月至第 9-10 月组织，每阶段以脚本与数据版本验收。",
            "risks": "风险与可行性：关注低资源标注稀缺、领域偏移与数据许可合规，安排跨领域稳健性检验。",
        }
        sections = []
        for index, key in enumerate(SECTION_ORDER):
            text = base[key]
            sections.append(Section(key=key, title=SECTION_TITLES[key],
                                    v1_text=text,
                                    v2_text=text + "本次修订补充了可核验的论证与对照安排。",
                                    order=index))
        return sections

    def fixture_changes() -> list[ChangeItem]:
        return [
            ChangeItem("R1", "补充方法学论证", "must", "high", "methods",
                       "评审甲", "2026-01-08"),
            ChangeItem("S1", "增加对照实验", "should", "low", "methods",
                       "评审丙", "2026-01-08"),
            ChangeItem("S2", "补充稳健性讨论", "discuss", "medium", "risks",
                       "评审乙", "2026-01-08"),
        ]

    def fixture_decisions() -> list[RevisionDecision]:
        return [
            RevisionDecision("R1", "adopt",
                             "已在方法章节补充参数效率与收敛判据的可复算论证",
                             "v2:methods#arg", "研究生", "2026-01-18", "methods"),
            RevisionDecision("S1", "reject",
                             "规则方法召回偏低，纳入会稀释核心贡献，故明确不采纳",
                             "minutes#s1", "研究生", "2026-01-19", "methods"),
            RevisionDecision("S2", "adopt",
                             "已在风险章节加入跨领域稳健性检验的具体安排",
                             "v2:risk#loocv", "研究生", "2026-01-19", "risks"),
        ]

    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_PDF,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b \n c "), "a b c"))
    cases.append(_case("ascii_transcribe_cjk_punct",
                       ascii_transcribe("中文，A"), "??,A"))
    cases.append(_case("ascii_transcribe_latin_accent",
                       ascii_transcribe("cafe"), "cafe"))
    cases.append(_case("ascii_transcribe_e_acute",
                       ascii_transcribe("café"), "cafe"))
    cases.append(_case("wrap_hard_cut", wrap_text("abcdef", 3), ["abc", "def"]))
    cases.append(_case("wrap_on_space", wrap_text("hello world", 5),
                       ["hello", "world"]))
    cases.append(_case("wrap_empty", wrap_text("", 10), [" "]))
    cases.append(_case("tokenize_mixed", tokenize("中文 NER"),
                       ["中", "文", "NER"]))
    cases.append(_case("normalize_tokens_lower", normalize_tokens("中文 NER"),
                       ["中", "文", "ner"]))
    cases.append(_case("sha256_abc_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_len", len(sha256_text("abc")), 64))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    # 经典 LCS 参考值：LCS("ABCBDAB","BDCABA") == 4。
    cases.append(_case("lcs_classic_reference",
                       lcs_length(list("ABCBDAB"), list("BDCABA")), 4))
    cases.append(_case("lcs_matrix_diagonal",
                       lcs_matrix(["a", "b"], ["a", "b"])[2][2], 2))
    cases.append(_case("lcs_empty", lcs_length([], ["a", "b"]), 0))

    diff = section_diff("a b c", "a c d", "x")
    cases.append(_case("section_diff_added", diff.added, 1))
    cases.append(_case("section_diff_removed", diff.removed, 1))
    cases.append(_case("section_diff_unchanged", diff.unchanged, 2))
    cases.append(_case("section_diff_ratio",
                       diff.change_ratio, 0.333333, tolerance=1e-6))
    cases.append(_case("section_diff_replay",
                       diff_replay(diff.ops, normalize_tokens("a b c")),
                       normalize_tokens("a c d")))
    cases.append(_case("section_diff_verify_replay",
                       verify_diff_replay(diff, "a b c", "a c d"), True))
    cases.append(_case("diff_text_has_delete",
                       "- b" in render_diff_text(diff.ops), True))
    cases.append(_case("diff_text_has_insert",
                       "+ d" in render_diff_text(diff.ops), True))
    bad_replay = False
    try:
        diff_replay([["equal", "z"]], ["a"])
    except PdfBuildError:
        bad_replay = True
    cases.append(_case("diff_replay_detects_mismatch", bad_replay, True))

    sections = fixture_sections()
    changes = fixture_changes()
    decisions = fixture_decisions()
    diff_map = diff_all_sections(sections)
    cases.append(_case("diff_all_sections_count", len(diff_map), 6))
    cases.append(_case("diff_all_changed",
                       sum(1 for d in diff_map.values() if d.has_changes), 6))
    stats = compute_diff_statistics(diff_map)
    cases.append(_case("diff_stats_changed_sections",
                       stats["changed_sections"], 6))
    cases.append(_case("diff_stats_mean_bounded",
                       0.0 <= stats["mean_change_ratio"] <= 1.0, True))
    cases.append(_case("compute_diff_statistics_empty",
                       compute_diff_statistics({})["section_count"], 0))

    change_index = build_change_index(changes)
    cases.append(_case("change_index_size", len(change_index), 3))
    decision_index = build_decision_index(decisions, change_index)
    cases.append(_case("decision_index_size", len(decision_index), 3))
    cases.append(_case("detect_unresponded_none",
                       detect_unresponded(changes, decision_index), []))
    cases.append(_case("detect_unresponded_missing",
                       detect_unresponded(changes, {"R1": decisions[0]}),
                       ["S1", "S2"]))
    dup_raises = False
    try:
        build_change_index([ChangeItem("R1", "x", "must", "high", "methods", "", ""),
                            ChangeItem("R1", "y", "must", "high", "methods", "", "")])
    except ChangeBindingError:
        dup_raises = True
    cases.append(_case("duplicate_change_raises", dup_raises, True))
    orphan_raises = False
    try:
        build_decision_index([RevisionDecision("ZZ", "adopt", "r", "", "", "", "")],
                             change_index)
    except ChangeBindingError:
        orphan_raises = True
    cases.append(_case("orphan_decision_raises", orphan_raises, True))

    bindings = bind_decisions(changes, decisions, sections, diff_map, change_index)
    cases.append(_case("bindings_count", len(bindings), 3))
    cases.append(_case("bindings_all_closed",
                       all(b.is_closed for b in bindings), True))
    closure = compute_closure(bindings)
    cases.append(_case("closure_required_rate", closure["required_closure_rate"], 1.0))
    cases.append(_case("closure_all_required_closed",
                       closure["all_required_closed"], True))
    cases.append(_case("closure_unresponded_zero",
                       closure["unresponded_count"], 0))
    cases.append(_case("closure_suggested_ok",
                       closure["all_suggested_have_decision"], True))
    partial = bind_decisions(changes, decisions[:2], sections, diff_map, change_index)
    cases.append(_case("partial_binding_unresponded",
                       any(b.closure_status == CLOSURE_UNRESPONDED
                           for b in partial), True))

    struct = validate_section_structure(sections, list(SECTION_ORDER))
    cases.append(_case("structure_ok", struct["ok"], True))
    cases.append(_case("structure_order_ok", struct["order_ok"], True))
    broken = validate_section_structure(list(reversed(sections)),
                                        list(SECTION_ORDER))
    cases.append(_case("structure_detects_bad_order", broken["ok"], False))
    five = validate_five_elements(sections)
    cases.append(_case("five_elements_all_present", five["all_present"], True))
    cases.append(_case("five_elements_count", five["present_count"], 5))

    meta = {
        "version_from": "v1", "version_to": "v2",
        "reviewer": "评审", "supervisor": "导师", "meeting_ref": "m1",
        "review_date": "2026-01-08", "revision_date": "2026-01-20",
    }
    cases.append(_case("meta_valid", validate_revision_meta(meta)["ok"], True))
    bad_meta = dict(meta)
    bad_meta["revision_date"] = "2026-01-01"
    cases.append(_case("meta_detects_bad_order",
                       validate_revision_meta(bad_meta)["ok"], False))
    cases.append(_case("parse_date_iso", parse_date("2025-03-14").isoformat(),
                       "2025-03-14"))
    cases.append(_case("parse_date_slash", parse_date("2025/3/4").isoformat(),
                       "2025-03-04"))
    cases.append(_case("parse_date_cn", parse_date("2025年3月4日").isoformat(),
                       "2025-03-04"))
    invalid_date = False
    try:
        parse_date("2025-02-30")
    except ValueError:
        invalid_date = True
    cases.append(_case("parse_date_invalid_raises", invalid_date, True))

    v1_fp = fingerprint_sections(sections, "v1", version=1)
    v2_fp = fingerprint_sections(sections, "v2", version=2)
    cases.append(_case("fingerprints_distinct",
                       v1_fp.sha256 != v2_fp.sha256, True))
    cases.append(_case("fingerprint_section_count", v2_fp.section_count, 6))
    cases.append(_case("fingerprint_text_chars",
                       fingerprint_text("abc", "t").char_count, 3))
    cases.append(_case("fingerprint_text_tokens",
                       fingerprint_text("abc", "t").token_count, 1))

    full_data = ProposalRevision(
        project_title="自检项目", research_question="自检问题",
        revision_meta=dict(meta), section_order=list(SECTION_ORDER),
        sections=sections, required_changes=[changes[0]],
        suggested_changes=changes[1:], decisions=decisions,
        method_argument="指令微调与检索增强两条技术路线的方法论证与可复算收敛判据说明",
        data_origin=DATA_ORIGIN_SYNTHETIC, notice=SELFTEST_NOTICE,
        config={"pdf_font_size": PDF_FONT_SIZE})
    mcheck = validate_method_argument(full_data)
    cases.append(_case("method_argument_ok", mcheck["ok"], True))
    cases.append(_case("method_argument_overlap",
                       mcheck["token_overlap"] > 0, True))

    cases.append(_case("pdf_escape", _pdf_escape("(x)\\y"), r"\(x\)\\y"))
    cases.append(_case("pdf_line_style_bold", _pdf_line_style("## Head"),
                       ("F2", "Head")))
    cases.append(_case("pdf_line_style_body", _pdf_line_style("plain"),
                       ("F1", "plain")))
    cases.append(_case("pdf_date_string",
                       _pdf_date_string("2026-01-20T00:00:00+00:00"),
                       "D:20260120000000Z"))
    stream = _pdf_content_stream(["one", "## two"], PDF_FONT_SIZE, PDF_LEADING)
    cases.append(_case("pdf_stream_has_bt_et",
                       "BT" in stream and "ET" in stream, True))

    pdf = render_pdf_document("自检标题",
                              ["# 章节甲", "正文 A", "正文 B"] * 30,
                              creation_date="2026-01-20T00:00:00+00:00")
    v = validate_pdf_bytes(pdf)
    cases.append(_case("pdf_starts_header", pdf.startswith(b"%PDF-1.4"), True))
    cases.append(_case("pdf_ends_eof", pdf.rstrip().endswith(b"%%EOF"), True))
    cases.append(_case("pdf_has_catalog", b"/Type /Catalog" in pdf, True))
    cases.append(_case("pdf_has_xref", b"xref" in pdf, True))
    cases.append(_case("pdf_all_ok", v["all_ok"], True))
    cases.append(_case("pdf_startxref_offset", v["startxref_offset_valid"], True))
    cases.append(_case("pdf_object_offsets", v["object_offsets_valid"], True))
    cases.append(_case("pdf_length_consistent",
                       v["length_fields_consistent"], True))
    cases.append(_case("pdf_page_stream_match",
                       v["page_count_matches_streams"], True))
    cases.append(_case("pdf_multi_page", v["page_count_declared"] >= 2, True))
    cases.append(_case("pdf_endobj_matches", v["endobj_count_matches"], True))
    cases.append(_case("pdf_deterministic",
                       build_pdf_14("T", ["a", "b"],
                                    creation_date="2026-01-20T00:00:00+00:00")
                       == build_pdf_14("T", ["a", "b"],
                                       creation_date="2026-01-20T00:00:00+00:00"),
                       True))
    cases.append(_case("pdf_rejects_garbage",
                       validate_pdf_bytes(b"not a pdf")["all_ok"], False))

    bundle = build_bundle(full_data, bindings, closure, diff_map, stats,
                          v1_fp, v2_fp, fingerprint_text(full_data.method_argument, "arg"),
                          struct, five, mcheck,
                          validate_revision_meta(meta), v)
    md = render_markdown(bundle, [Check("self_test_check", True, "自测构造")])
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    cases.append(_case("markdown_has_origin",
                       full_data.data_origin in md, True))
    cases.append(_case("markdown_has_all_sections",
                       all(s.key in md for s in sections), True))
    pdf_lines = render_pdf_lines(bundle, [Check("self_test_check", True, "自测构造")])
    cases.append(_case("pdf_lines_nonempty", len(pdf_lines) > 20, True))

    for label, obj in (
        ("roundtrip_change", changes[0]),
        ("roundtrip_decision", decisions[0]),
        ("roundtrip_section", sections[0]),
        ("roundtrip_binding", bindings[0]),
        ("roundtrip_diff", diff_map["methods"]),
        ("roundtrip_fingerprint", v2_fp),
    ):
        cases.append(_case(label, type(obj).from_dict(obj.to_dict()).to_dict(),
                           obj.to_dict()))
    cases.append(_case("roundtrip_dataset",
                       ProposalRevision.from_dict(full_data.to_dict()).to_dict(),
                       full_data.to_dict()))
    cases.append(_case("binding_csv_rows",
                       len(render_binding_rows(bindings, change_index)), 3))
    cases.append(_case("diff_csv_rows",
                       len(render_diff_op_rows(diff_map)),
                       sum(d.op_count for d in diff_map.values())))
    cases.append(_case("closure_csv_rows", len(render_closure_rows(bindings)), 3))
    return cases


# ---------------------------------------------------------------------------
# 9. 步骤实现
# ---------------------------------------------------------------------------


class Step011(Step):
    """011 proposal_revision：真实的意见绑定、版本 diff、指纹与合法 PDF 生成。"""

    SPEC_NUM = 11  # 与 steps_data.py 的 num=11 对应（审计按字面量校验）
    requires_human = True
    description = ("按导师意见修订开题报告：逐条绑定回应、逐章节 LCS diff、"
                   "修订前后指纹、结构与五要素校验，并生成合法 PDF 1.4 与 .md 全文")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.data: ProposalRevision | None = None
        self.bindings: list[ChangeBinding] = []
        self.closure: dict[str, Any] = {}
        self.diff_map: dict[str, SectionDiff] = {}
        self.diff_stats: dict[str, Any] = {}
        self.v1_fp = Fingerprint()
        self.v2_fp = Fingerprint()
        self.arg_fp = Fingerprint()
        self.structure: dict[str, Any] = {}
        self.five: dict[str, Any] = {}
        self.method_check: dict[str, Any] = {}
        self.meta_check: dict[str, Any] = {}
        self.pdf_check: dict[str, Any] = {}
        self.unresponded: list[str] = []
        self.bundle: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.data = load_payload(self.ctx)

    def _compute(self) -> None:
        assert self.data is not None
        data = self.data
        change_index = build_change_index(data.all_changes)
        decision_index = build_decision_index(data.decisions, change_index)
        self.unresponded = detect_unresponded(data.all_changes, decision_index)
        self.diff_map = diff_all_sections(data.sections)
        self.diff_stats = compute_diff_statistics(self.diff_map)
        self.bindings = bind_decisions(
            data.all_changes, data.decisions, data.sections,
            self.diff_map, change_index)
        self.closure = compute_closure(self.bindings)
        self.v1_fp = fingerprint_sections(data.sections, "v1", version=1)
        self.v2_fp = fingerprint_sections(data.sections, "v2", version=2)
        self.arg_fp = fingerprint_text(data.method_argument, "method_argument")
        self.structure = validate_section_structure(
            data.sections, data.section_order)
        self.five = validate_five_elements(data.sections)
        self.method_check = validate_method_argument(data)
        self.meta_check = validate_revision_meta(data.revision_meta)

    def _write(self) -> list[Path]:
        assert self.data is not None
        data = self.data
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []

        # 主产物名严格取自 spec_of(STEP_NUM).artifact_rel。
        main_rel = self.spec.artifact_rel
        preview_bundle = build_bundle(
            data, self.bindings, self.closure, self.diff_map, self.diff_stats,
            self.v1_fp, self.v2_fp, self.arg_fp, self.structure, self.five,
            self.method_check, self.meta_check, {})
        pdf_lines = render_pdf_lines(preview_bundle)
        pdf_bytes = render_pdf_document(
            f"011 {data.project_title}", pdf_lines,
            author=str(data.revision_meta.get("supervisor", "")),
            creation_date=str(data.revision_meta.get("revision_date", "")))
        self.pdf_check = validate_pdf_bytes(pdf_bytes)
        self.bundle = build_bundle(
            data, self.bindings, self.closure, self.diff_map, self.diff_stats,
            self.v1_fp, self.v2_fp, self.arg_fp, self.structure, self.five,
            self.method_check, self.meta_check, self.pdf_check)

        written.append(store.write_bytes(main_rel, pdf_bytes))
        written.append(store.write_json(ARTIFACT_DATASET,
                                        render_dataset_payload(self.bundle)))
        written.append(store.write_csv(
            ARTIFACT_BINDING_CSV,
            render_binding_rows(self.bindings, data.change_index),
            fieldnames=list(BINDING_CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_DIFF_JSON,
                                        render_diff_payload(self.bundle)))
        written.append(store.write_csv(
            ARTIFACT_DIFF_CSV, render_diff_op_rows(self.diff_map),
            fieldnames=list(DIFF_CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_FINGERPRINT_JSON,
                                        render_fingerprint_payload(self.bundle)))
        written.append(store.write_csv(
            ARTIFACT_CLOSURE_CSV, render_closure_rows(self.bindings),
            fieldnames=list(CLOSURE_CSV_FIELDS)))
        written.append(store.write_json(ARTIFACT_PDF_CHECK,
                                        render_pdf_check_payload(self.pdf_check)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.bundle, self.config,
                                        self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        # .md 全文里要渲染验收断言表，存在自引用；两遍渲染使表内状态与最终一致。
        preview_checks = self._checks(report_text="", pdf_bytes=pdf_bytes)
        preview_report = render_markdown(self.bundle, preview_checks)
        written.append(store.write_text(ARTIFACT_MD, preview_report))
        final_checks = self._checks(report_text=preview_report,
                                    pdf_bytes=pdf_bytes)
        final_report = render_markdown(self.bundle, final_checks)
        store.write_text(ARTIFACT_MD, final_report)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._compute()
        written = self._write()
        assert self.data is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": len(self.data.sections),
                "required_change_count": len(self.data.required_changes),
                "suggested_change_count": len(self.data.suggested_changes),
                "decision_count": len(self.data.decisions),
                "bound_change_count": len(self.bindings),
                "required_closure_rate": self.closure["required_closure_rate"],
                "unresponded_change_count": self.closure["unresponded_count"],
                "changed_section_count": self.diff_stats["changed_sections"],
                "total_added_tokens": self.diff_stats["total_added"],
                "total_removed_tokens": self.diff_stats["total_removed"],
                "v1_sha256": self.v1_fp.sha256,
                "v2_sha256": self.v2_fp.sha256,
                "pdf_bytes": len(self.store.resolve(self.spec.artifact_rel)
                                 .read_bytes()),
                "pdf_all_ok": bool(self.pdf_check.get("all_ok")),
                "pdf_pages": self.pdf_check.get("page_count_declared", 0),
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.data.data_origin,
            },
            note="章节正文、评审意见、回应理由、方法论证均来自输入材料；"
                 "程序只做绑定、LCS 差异复算、指纹、结构校验与合法 PDF 构造，不代写研究内容",
        )

    def _checks(self, *, report_text: str | None = None,
                pdf_bytes: bytes | None = None) -> list[Check]:
        """把 011 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        data = self.data
        checks: list[Check] = []
        if data is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        if pdf_bytes is None:
            pdf_path = self.store.resolve(self.spec.artifact_rel)
            pdf_bytes = pdf_path.read_bytes() if pdf_path.exists() else b""

        checks.append(Check(
            "required_changes_all_closed",
            bool(self.closure.get("all_required_closed"))
            and self.closure.get("required_closure_rate") == 1.0,
            f"必须改项 {self.closure.get('required_closed')}"
            f"/{self.closure.get('required_total')} 闭环，"
            f"闭环率 {self.closure.get('required_closure_rate')}",
            ARTIFACT_DATASET))
        checks.append(Check(
            "suggested_changes_have_adopt_or_reject_reason",
            bool(self.closure.get("all_suggested_have_decision")),
            f"建议改项有采纳/不采纳理由 "
            f"{self.closure.get('suggested_with_rationale')}"
            f"/{self.closure.get('suggested_total')}",
            ARTIFACT_CLOSURE_CSV))
        checks.append(Check(
            "no_unresponded_review_comments",
            self.closure.get("unresponded_count") == 0
            and not self.unresponded,
            f"未回应意见 {len(self.unresponded)} 条：{self.unresponded}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_change_bound_to_exactly_one_decision",
            len(self.bindings) == len(data.all_changes)
            and all(b.is_responded for b in self.bindings),
            f"绑定 {len(self.bindings)} 条 / 意见 {len(data.all_changes)} 条",
            ARTIFACT_BINDING_CSV))
        must_diff_ok = all(
            b.section_changed for b in self.bindings
            if b.category == REQUIRED_CATEGORY and b.action == ADOPT_ACTION)
        checks.append(Check(
            "every_adopted_required_change_has_section_diff",
            bool([b for b in self.bindings
                  if b.category == REQUIRED_CATEGORY and b.action == ADOPT_ACTION])
            and must_diff_ok,
            "被采纳的必须改项，其绑定章节 v1→v2 确有 LCS diff 改动",
            ARTIFACT_DIFF_JSON))
        checks.append(Check(
            "section_structure_valid",
            bool(self.structure.get("ok")),
            f"结构问题 {self.structure.get('issues')}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "five_elements_all_present",
            bool(self.five.get("all_present")),
            f"五要素落实 {self.five.get('present_count')}/{self.five.get('total')}",
            ARTIFACT_DATASET))
        checks.append(Check(
            "method_argument_substantiated",
            bool(self.method_check.get("ok")),
            f"方法论证词元重叠 {self.method_check.get('token_overlap')}，"
            f"Jaccard {self.method_check.get('jaccard')}",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "revision_meta_valid",
            bool(self.meta_check.get("ok")),
            f"版本元信息问题 {self.meta_check.get('issues')}",
            ARTIFACT_VERIFICATION))
        replay_ok = bool(self.diff_map) and all(
            verify_diff_replay(self.diff_map[key],
                               data.section_map[key].v1_text,
                               data.section_map[key].v2_text)
            for key in self.diff_map)
        checks.append(Check(
            "diff_computed_and_replayable_all_sections",
            len(self.diff_map) == len(data.sections) and replay_ok,
            f"{len(self.diff_map)} 个章节的 LCS diff 均可从 v1 重放到 v2",
            ARTIFACT_DIFF_JSON))
        checks.append(Check(
            "revision_has_real_text_changes",
            self.diff_stats.get("changed_sections", 0) > 0
            and (self.diff_stats.get("total_added", 0)
                 + self.diff_stats.get("total_removed", 0)) > 0,
            f"改动章节 {self.diff_stats.get('changed_sections')}，"
            f"新增 {self.diff_stats.get('total_added')} / "
            f"删除 {self.diff_stats.get('total_removed')} 词元",
            ARTIFACT_DIFF_JSON))
        checks.append(Check(
            "v1_v2_fingerprints_distinct",
            self.v1_fp.sha256 != self.v2_fp.sha256
            and bool(self.v1_fp.sha256) and bool(self.v2_fp.sha256),
            f"v1 {self.v1_fp.digest_prefix} vs v2 {self.v2_fp.digest_prefix}",
            ARTIFACT_FINGERPRINT_JSON))
        recomputed_v2 = fingerprint_sections(data.sections, "v2", version=2)
        checks.append(Check(
            "v2_fingerprint_recomputable_from_text",
            recomputed_v2.sha256 == self.v2_fp.sha256,
            "从 v2 章节全文复算的 SHA-256 与记录一致",
            ARTIFACT_FINGERPRINT_JSON))
        checks.append(Check(
            "pdf_is_valid_pdf_14",
            bool(pdf_bytes) and pdf_bytes.startswith(b"%PDF-1.4")
            and bool(self.pdf_check.get("all_ok")),
            f"PDF 字节自检 all_ok={self.pdf_check.get('all_ok')}，"
            f"对象数 {self.pdf_check.get('object_count')}",
            ARTIFACT_PDF_CHECK))
        checks.append(Check(
            "pdf_xref_and_length_bytes_consistent",
            bool(self.pdf_check.get("startxref_offset_valid"))
            and bool(self.pdf_check.get("object_offsets_valid"))
            and bool(self.pdf_check.get("length_fields_consistent")),
            "xref 逐对象偏移、startxref 指向、/Length 与实际流长度均一致",
            ARTIFACT_PDF_CHECK))
        checks.append(Check(
            "pdf_not_a_renamed_markdown",
            bool(pdf_bytes) and not pdf_bytes.startswith(b"# ")
            and b"/Type /Catalog" in pdf_bytes
            and b"%%EOF" in pdf_bytes and len(pdf_bytes) > 500,
            "主产物为真 PDF 对象表字节，而非改名后的 Markdown 文本",
            self.spec.artifact_rel))
        checks.append(Check(
            "md_full_text_contains_all_sections",
            bool(report_text) and all(
                s.key in report_text and s.v2_text in report_text
                for s in data.sections),
            ".md 全文包含全部章节键与 v2 中文正文",
            ARTIFACT_MD))
        try:
            dataset_payload = self.store.read_json(ARTIFACT_DATASET)
            rebuilt = ProposalRevision.from_dict(dataset_payload["dataset"])
            roundtrip_ok = rebuilt.to_dict() == dataset_payload["dataset"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok = False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok, "结构化 JSON 反序列化后与写入内容一致",
            ARTIFACT_DATASET))
        try:
            binding_rows = io.read_csv(self.store.resolve(ARTIFACT_BINDING_CSV))
        except (FileNotFoundError, OSError, ValueError):
            binding_rows = []
        checks.append(Check(
            "binding_csv_row_count_matches",
            len(binding_rows) == len(self.bindings),
            f"绑定 CSV {len(binding_rows)} 行 / 意见 {len(self.bindings)} 条",
            ARTIFACT_BINDING_CSV))
        try:
            diff_rows = io.read_csv(self.store.resolve(ARTIFACT_DIFF_CSV))
        except (FileNotFoundError, OSError, ValueError):
            diff_rows = []
        grouped: dict[str, list[tuple[int, str, str]]] = {}
        for row in diff_rows:
            grouped.setdefault(str(row["section_key"]), []).append(
                (int(row["op_index"]), str(row["op"]), str(row["text"])))
        csv_replay_ok = bool(grouped) and set(grouped) == set(data.section_map)
        if csv_replay_ok:
            for key, records in grouped.items():
                ordered = [[op, text] for _, op, text in sorted(records)]
                section = data.section_map[key]
                try:
                    rebuilt_tokens = diff_replay(
                        ordered, normalize_tokens(section.v1_text))
                except PdfBuildError:
                    csv_replay_ok = False
                    break
                if rebuilt_tokens != normalize_tokens(section.v2_text):
                    csv_replay_ok = False
                    break
        checks.append(Check(
            "diff_ops_replayable_from_csv",
            csv_replay_ok,
            "从 diff CSV 读取的操作序列可精确重建 v2 词元序列",
            ARTIFACT_DIFF_CSV))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and data.data_origin in report_text,
            f"报告声明数据来源 {data.data_origin}", ARTIFACT_MD))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核", ARTIFACT_MD))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step011


# ---------------------------------------------------------------------------
# 10. 独立 CLI：本文件可单独运行自检整步
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 011 proposal_revision：意见绑定、LCS 版本 diff、"
                    "指纹与合法 PDF 1.4 生成")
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

