# -*- coding: utf-8 -*-
"""步骤 012/100 · proposal_defense（开题答辩，记录评委问题与答复）。

规格（唯一来源：项目根 steps_data.py 的 num=12 记录，本模块不复制假规格）：
    职责  : 开题答辩，记录关键质疑
    输入  : 011 开题报告 v2 + 答辩 PPT
    输出  : 答辩质疑清单 + 回应
    产物  : outputs/012_defense_qa.md
    验收  : 每个质疑有回应或待办；待办进入 research_tasks.md 跟踪

本模块把「评委质疑 + 现场答复 + 待办」变成一份带 schema、带闭环状态机、
带程序化验收的结构化答辩记录。它真实完成的软件工作有七项：

    1. 问答 schema：每条记录含编号 / 提问人 / 问题 / 答复 / 依据 / 状态，
       外加分类、严重度、闭环状态与状态转移时间线。
    2. 闭环状态机：raised → answered/task/deferred/unanswered → closed/tracked，
       每条转移都经 VALID_TRANSITIONS 校验，非法转移即抛错。
    3. 未答复检测：无答复、答复为空、状态非法的质疑被显式列出。
    4. 问题分类统计：按类别、严重度、状态交叉统计，比例可复算。
    5. 评委信息与日期校验：人数、主席唯一性、角色/邮箱合法、出席一致性，
       答辩日期窗口、提问/答复/待办截止日期的时序一致性。
    6. 多格式渲染：同一份真实记录渲染为 md / json / csv / jsonl / txt / html，
       并单列待办跟踪明细，对应验收里的 research_tasks.md 跟踪要求。
    7. 结论明确：由逐条闭环状态与未答复计数推导结构化判定（verdict），
       不手写、不预设通过或否定的结论文字。

它明确不做、也绝不伪装做的事：
    * **不假装程序能替人答辩**。``requires_human = True``；每条答复的正文、
      依据、答复人、答复时间、证据引用全部来自
      ``selftest_inputs/012_input.json``（自检）或 ``inputs/``（真实），
      缺输入即由框架抛 EvidenceError 阻塞，程序不生成任何答复内容。
    * 不把「有待办」说成「已闭环」。状态机把 task/deferred 记为跟踪中，
      只有答复已核实才推进到 closed；判定由计数推导，不美化。
    * 不把本地 schema 校验说成评委已认可。报告显式写出判定层级。
    * 不把自检合成数据冒充科研材料：所有产物标记 data_origin，
      selftest 模式标记 SYNTHETIC_SELFTEST。

模块自包含：仅依赖执行框架 research_agent.core / io / spec 与 Python 标准库；
所有日期解析、状态机、分类统计、校验、渲染、自测均在本文件内实现，可直接单跑：

    python 012_proposal_defense/s012_proposal_defense.py --self-test
    python 012_proposal_defense/s012_proposal_defense.py --selftest
    python -m research_agent run 012 --selftest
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

# 本实现文件位于步骤自己的文件夹内（012_proposal_defense/），不是 Python 包。
# 加入项目根，使 `python 012_proposal_defense/s012_proposal_defense.py --self-test`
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

STEP_NUM = 12
SLUG = "proposal_defense"
INPUT_NAME = "012_input"

# 主产物名与 spec_of(STEP_NUM).artifact_rel 保持一致（self_test 中断言相等）。
ARTIFACT_MD = "012_defense_qa.md"
ARTIFACT_JSON = "012_defense_dataset.json"
ARTIFACT_QA_CSV = "012_qa_records.csv"
ARTIFACT_QA_JSONL = "012_qa_records.jsonl"
ARTIFACT_CLASS_JSON = "012_classification.json"
ARTIFACT_CLASS_CSV = "012_classification.csv"
ARTIFACT_TASK_CSV = "012_tasks.csv"
ARTIFACT_PANEL_CSV = "012_panel.csv"
ARTIFACT_PLAIN = "012_defense_qa.txt"
ARTIFACT_HTML = "012_defense_qa.html"
ARTIFACT_TASKS = "012_research_tasks.md"
ARTIFACT_VERIFICATION = "012_verification.json"
ARTIFACT_SELFTEST = "012_self_test.json"

# 评委角色、问题类别、严重度、答复状态、待办状态枚举。
ROLES = frozenset({"chair", "member", "external", "advisor", "secretary"})
CHAIR_ROLE = "chair"
QUESTION_CATEGORIES = (
    "statistics", "novelty", "methodology", "ethics", "feasibility",
    "resources", "literature", "writing", "generality", "other",
)
SEVERITIES = ("high", "medium", "low")
ANSWER_STATUSES = ("answered", "deferred", "task", "withdrawn")
TASK_STATUSES = ("open", "in_progress", "done")
TRACK_TARGET = "research_tasks.md"

# 闭环状态机：键为当前状态，值为允许转移到的状态集合。
CLOSURE_STATES = (
    "raised", "answered", "task", "deferred", "tracked",
    "unanswered", "withdrawn", "closed",
)
VALID_TRANSITIONS: dict[str, frozenset[str]] = {
    "raised": frozenset({"answered", "task", "deferred", "unanswered",
                         "withdrawn"}),
    "answered": frozenset({"closed"}),
    "task": frozenset({"tracked", "closed"}),
    "deferred": frozenset({"tracked", "closed", "answered"}),
    "tracked": frozenset({"closed"}),
    "unanswered": frozenset({"answered", "task", "deferred"}),
    "withdrawn": frozenset({"closed"}),
    "closed": frozenset(),
}

# 判定枚举与状态标签（由计数推导，不是写死的结论文字）。
VERDICT_ALL_CLOSED = "all_closed"
VERDICT_WITH_TASKS = "closed_with_tasks"
VERDICT_INCOMPLETE = "incomplete"
VERDICTS = (VERDICT_ALL_CLOSED, VERDICT_WITH_TASKS, VERDICT_INCOMPLETE)
VERDICT_LABELS = {
    VERDICT_ALL_CLOSED: "全部质疑已闭环",
    VERDICT_WITH_TASKS: "答复已记录并保留待办跟踪项",
    VERDICT_INCOMPLETE: "存在未答复项或未通过评委校验，暂不闭环",
}

MIN_PANEL_MEMBERS = 3
MIN_QUESTION_CHARS = 6
MIN_RESPONSE_CHARS = 8
MIN_BASIS_CHARS = 4
MIN_NAME_CHARS = 1
MAX_FUTURE_DAYS = 30
MAX_PAST_DAYS = 3650
DEFAULT_REFERENCE_DATE = ""

SELFTEST_NOTICE = "SYNTHETIC SELFTEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"
DATA_ORIGIN_SYNTHETIC = "SYNTHETIC_SELFTEST"

# 编译期正则。
QID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,15}$")
TASK_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,15}$")
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
SLASH_DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
CN_DATE_RE = re.compile(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$")
VERSION_RE = re.compile(r"^v\d+(?:\.\d+)*$", re.IGNORECASE)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EVIDENCE_REF_RE = re.compile(r"^[A-Za-z0-9_.:#/\-]+$")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
WORD_RE = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]")
WHITESPACE_RE = re.compile(r"\s+")
MARKDOWN_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
HTML_SPECIAL_RE = re.compile(r"[&<>\"']")

# 分类关键词兜底规则：当 category 字段不在枚举内时按问题文本推断。
CATEGORY_KEYWORDS = (
    ("statistics", ("功效", "样本", "统计", "显著", "置信", "功效分析")),
    ("novelty", ("创新", "新颖", "增量", "贡献", "区别", "已有工作")),
    ("methodology", ("方法", "评测", "指标", "偏移", "外推", "稳健")),
    ("ethics", ("伦理", "合规", "许可", "隐私", "审查")),
    ("feasibility", ("可行", "回退", "失败", "实现", "资源受限")),
    ("resources", ("进度", "缓冲", "时间", "预算", "排期")),
    ("literature", ("文献", "综述", "引用", "相关工作")),
    ("writing", ("写作", "表述", "结构", "章节")),
    ("generality", ("泛化", "通用", "跨领域", "外推")),
)

# CSV 列名（固定顺序，便于复算）。
QA_CSV_FIELDS = (
    "question_id", "asker", "question", "answer", "basis", "status",
    "closure_state", "category", "severity", "responder", "responded_at",
    "task_id", "evidence_ref_count", "issue_count",
)
CLASS_CSV_FIELDS = (
    "category", "count", "answered", "task", "deferred", "unanswered",
    "high_severity", "ratio",
)
TASK_CSV_FIELDS = (
    "task_id", "question_id", "description", "owner", "due_date",
    "tracked_in", "status",
)
PANEL_CSV_FIELDS = (
    "member_id", "name", "role", "affiliation", "expertise", "email", "attend",
)

HTML_ESCAPE_MAP = {
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序错误」
# ---------------------------------------------------------------------------


class DefenseSchemaError(ValueError):
    """答辩材料结构不符合 012 schema（缺字段、类型错、声明缺失）。"""


class UnansweredQuestionError(RuntimeError):
    """存在未答复或答复不完整的质疑，闭环无法成立。"""


class StateTransitionError(ValueError):
    """闭环状态机出现非法状态转移。"""


class PanelValidationError(ValueError):
    """评委信息不合规（人数、主席、角色、邮箱、提问人引用）。"""


class DateValidationError(ValueError):
    """答辩日期或相关时序字段不合法。"""


class TaskTrackingError(ValueError):
    """待办未进入跟踪文件或缺责任字段。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（全部带显式 to_dict / from_dict，保证产物可往返）
# ---------------------------------------------------------------------------


@dataclass
class PanelMember:
    """一名答辩评委。``attend`` 记录是否实际出席。"""

    member_id: str = ""
    name: str = ""
    role: str = "member"
    affiliation: str = ""
    expertise: str = ""
    email: str = ""
    attend: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "member_id": self.member_id,
            "name": self.name,
            "role": self.role,
            "affiliation": self.affiliation,
            "expertise": self.expertise,
            "email": self.email,
            "attend": self.attend,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PanelMember":
        return cls(
            member_id=str(payload.get("member_id", "")),
            name=str(payload.get("name", "")),
            role=str(payload.get("role", "member")),
            affiliation=str(payload.get("affiliation", "")),
            expertise=str(payload.get("expertise", "")),
            email=str(payload.get("email", "")),
            attend=bool(payload.get("attend", True)),
        )

    @property
    def is_chair(self) -> bool:
        return self.role == CHAIR_ROLE

    @property
    def identity(self) -> str:
        return self.member_id.strip()


@dataclass
class DefenseQuestion:
    """一条评委质疑。``basis_required`` 表示答复必须附可核验依据。"""

    question_id: str = ""
    asker_id: str = ""
    question_text: str = ""
    category: str = "other"
    severity: str = "medium"
    raised_at: str = ""
    target_section: str = ""
    basis_required: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "asker_id": self.asker_id,
            "question_text": self.question_text,
            "category": self.category,
            "severity": self.severity,
            "raised_at": self.raised_at,
            "target_section": self.target_section,
            "basis_required": self.basis_required,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DefenseQuestion":
        return cls(
            question_id=str(payload.get("question_id", "")),
            asker_id=str(payload.get("asker_id", "")),
            question_text=str(payload.get("question_text", "")),
            category=str(payload.get("category", "other")),
            severity=str(payload.get("severity", "medium")),
            raised_at=str(payload.get("raised_at", "")),
            target_section=str(payload.get("target_section", "")),
            basis_required=bool(payload.get("basis_required", True)),
        )

    @property
    def identity(self) -> str:
        return self.question_id.strip()


@dataclass
class DefenseAnswer:
    """一条现场答复。``status`` 取 answered/task/deferred/withdrawn。"""

    question_id: str = ""
    response_text: str = ""
    basis: str = ""
    status: str = "answered"
    responder: str = ""
    responded_at: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    task_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "response_text": self.response_text,
            "basis": self.basis,
            "status": self.status,
            "responder": self.responder,
            "responded_at": self.responded_at,
            "evidence_refs": list(self.evidence_refs),
            "task_id": self.task_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DefenseAnswer":
        return cls(
            question_id=str(payload.get("question_id", "")),
            response_text=str(payload.get("response_text", "")),
            basis=str(payload.get("basis", "")),
            status=str(payload.get("status", "answered")),
            responder=str(payload.get("responder", "")),
            responded_at=str(payload.get("responded_at", "")),
            evidence_refs=[str(x) for x in payload.get("evidence_refs", [])],
            task_id=str(payload.get("task_id", "")),
        )

    @property
    def identity(self) -> str:
        return self.question_id.strip()

    @property
    def has_response(self) -> bool:
        return len(self.response_text.strip()) >= MIN_RESPONSE_CHARS


@dataclass
class DefenseTask:
    """一条待办跟踪记录，须落到 ``research_tasks.md`` 类的跟踪文件。"""

    task_id: str = ""
    question_id: str = ""
    description: str = ""
    owner: str = ""
    due_date: str = ""
    tracked_in: str = ""
    status: str = "open"

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "question_id": self.question_id,
            "description": self.description,
            "owner": self.owner,
            "due_date": self.due_date,
            "tracked_in": self.tracked_in,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DefenseTask":
        return cls(
            task_id=str(payload.get("task_id", "")),
            question_id=str(payload.get("question_id", "")),
            description=str(payload.get("description", "")),
            owner=str(payload.get("owner", "")),
            due_date=str(payload.get("due_date", "")),
            tracked_in=str(payload.get("tracked_in", "")),
            status=str(payload.get("status", "open")),
        )

    @property
    def identity(self) -> str:
        return self.task_id.strip()

    @property
    def is_tracked(self) -> bool:
        return self.tracked_in == TRACK_TARGET


@dataclass
class QARecord:
    """一条完整的问答绑定记录（编号/提问人/问题/答复/依据/状态 + 闭环扩展）。

    ``timeline`` 是闭环状态机的转移时间线，元素为 ``[from, to, event]``；
    ``issues`` 记录本条在 schema / 依据 / 跟踪校验中发现的全部问题。
    """

    question_id: str = ""
    asker: str = ""
    question: str = ""
    answer: str = ""
    basis: str = ""
    status: str = ""
    closure_state: str = "raised"
    category: str = "other"
    severity: str = "medium"
    responder: str = ""
    responded_at: str = ""
    task_id: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    timeline: list[list[str]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "asker": self.asker,
            "question": self.question,
            "answer": self.answer,
            "basis": self.basis,
            "status": self.status,
            "closure_state": self.closure_state,
            "category": self.category,
            "severity": self.severity,
            "responder": self.responder,
            "responded_at": self.responded_at,
            "task_id": self.task_id,
            "evidence_refs": list(self.evidence_refs),
            "timeline": [list(t) for t in self.timeline],
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QARecord":
        return cls(
            question_id=str(payload.get("question_id", "")),
            asker=str(payload.get("asker", "")),
            question=str(payload.get("question", "")),
            answer=str(payload.get("answer", "")),
            basis=str(payload.get("basis", "")),
            status=str(payload.get("status", "")),
            closure_state=str(payload.get("closure_state", "raised")),
            category=str(payload.get("category", "other")),
            severity=str(payload.get("severity", "medium")),
            responder=str(payload.get("responder", "")),
            responded_at=str(payload.get("responded_at", "")),
            task_id=str(payload.get("task_id", "")),
            evidence_refs=[str(x) for x in payload.get("evidence_refs", [])],
            timeline=[[str(x) for x in t] for t in payload.get("timeline", [])],
            issues=[str(x) for x in payload.get("issues", [])],
        )

    @property
    def is_closed(self) -> bool:
        return self.closure_state == "closed"

    @property
    def is_unanswered(self) -> bool:
        return self.closure_state in {"unanswered", "raised"} or not self.answer.strip()

    @property
    def has_task(self) -> bool:
        return bool(self.task_id)

    @property
    def issue_count(self) -> int:
        return len(self.issues)

    @property
    def schema_six_fields(self) -> tuple[str, str, str, str, str, str]:
        return (self.question_id, self.asker, self.question,
                self.answer, self.basis, self.status)


@dataclass
class ClassificationStat:
    """按问题类别聚合的统计（计数、状态分布、高严重度数、占比）。"""

    category: str = "other"
    count: int = 0
    answered: int = 0
    task: int = 0
    deferred: int = 0
    unanswered: int = 0
    high_severity: int = 0
    ratio: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "count": self.count,
            "answered": self.answered,
            "task": self.task,
            "deferred": self.deferred,
            "unanswered": self.unanswered,
            "high_severity": self.high_severity,
            "ratio": self.ratio,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClassificationStat":
        return cls(
            category=str(payload.get("category", "other")),
            count=int(payload.get("count", 0)),
            answered=int(payload.get("answered", 0)),
            task=int(payload.get("task", 0)),
            deferred=int(payload.get("deferred", 0)),
            unanswered=int(payload.get("unanswered", 0)),
            high_severity=int(payload.get("high_severity", 0)),
            ratio=float(payload.get("ratio", 0.0)),
        )

    @property
    def responded(self) -> int:
        return self.answered + self.task + self.deferred


@dataclass
class DefenseSession:
    """012 顶层数据集：一次开题答辩的全部录入材料。"""

    proposal_version: str = ""
    defense_date: str = ""
    reference_date: str = ""
    venue: str = ""
    session_note: str = ""
    panel: list[PanelMember] = field(default_factory=list)
    questions: list[DefenseQuestion] = field(default_factory=list)
    answers: list[DefenseAnswer] = field(default_factory=list)
    tasks: list[DefenseTask] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_version": self.proposal_version,
            "defense_date": self.defense_date,
            "reference_date": self.reference_date,
            "venue": self.venue,
            "session_note": self.session_note,
            "panel": [m.to_dict() for m in self.panel],
            "questions": [q.to_dict() for q in self.questions],
            "answers": [a.to_dict() for a in self.answers],
            "tasks": [t.to_dict() for t in self.tasks],
            "data_origin": self.data_origin,
            "notice": self.notice,
            "config": dict(self.config),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DefenseSession":
        return cls(
            proposal_version=str(payload.get("proposal_version", "")),
            defense_date=str(payload.get("defense_date", "")),
            reference_date=str(payload.get("reference_date", "")),
            venue=str(payload.get("venue", "")),
            session_note=str(payload.get("session_note", "")),
            panel=[PanelMember.from_dict(x) for x in payload.get("panel", [])],
            questions=[DefenseQuestion.from_dict(x)
                       for x in payload.get("questions", [])],
            answers=[DefenseAnswer.from_dict(x)
                     for x in payload.get("answers", [])],
            tasks=[DefenseTask.from_dict(x) for x in payload.get("tasks", [])],
            data_origin=str(payload.get("data_origin", "")),
            notice=str(payload.get("notice", "")),
            config=dict(payload.get("config", {})),
        )

    @property
    def panel_index(self) -> dict[str, PanelMember]:
        return {m.member_id: m for m in self.panel}

    @property
    def question_index(self) -> dict[str, DefenseQuestion]:
        return {q.question_id: q for q in self.questions}

    @property
    def answer_index(self) -> dict[str, DefenseAnswer]:
        return {a.question_id: a for a in self.answers}

    @property
    def task_index(self) -> dict[str, DefenseTask]:
        return {t.task_id: t for t in self.tasks}

    @property
    def question_ids(self) -> list[str]:
        return [q.question_id for q in self.questions]


# ---------------------------------------------------------------------------
# 3. 文本、日期与指纹算法（全部内联，仅用标准库）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """折叠连续空白为单个空格并去掉首尾空白。"""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKC 折叠全角/兼容字符，便于词元稳定比较。"""
    return unicodedata.normalize("NFKC", str(text))


def tokenize(text: str) -> list[str]:
    """中英文混合分词：拉丁词/数字为一个词元，每个 CJK 单字为一个词元。"""
    folded = normalize_whitespace(fold_unicode(str(text)))
    return [m.group(0) for m in WORD_RE.finditer(folded)]


def normalize_tokens(text: str) -> list[str]:
    """规范化后转小写词元序列。"""
    return [token.lower() for token in tokenize(text)]


def sha256_text(text: str) -> str:
    """对 UTF-8 文本计算 SHA-256 十六进制摘要。"""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    """对结构化对象做确定性 JSON 序列化后计算 SHA-256。"""
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离。"""
    a, b = list(str(left)), list(str(right))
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


def days_between(earlier: date, later: date) -> int:
    """返回 later - earlier 的天数（可为负）。"""
    return (later - earlier).days


def is_date_within_range(candidate: date, reference: date, *,
                         max_past_days: int = MAX_PAST_DAYS,
                         max_future_days: int = MAX_FUTURE_DAYS) -> bool:
    """候选日期须落在参考日前后允许窗口内。"""
    delta = days_between(reference, candidate)
    return -max_past_days <= delta <= max_future_days


def validate_email(raw: str) -> bool:
    """邮箱格式校验（编译期正则 + 基本长度约束）。"""
    text = str(raw).strip()
    return bool(EMAIL_RE.match(text)) and len(text) >= 5


def severity_weight(severity: str) -> int:
    """严重度权重：high=3, medium=2, low=1，未知=0。"""
    return {"high": 3, "medium": 2, "low": 1}.get(str(severity), 0)


def escape_md_cell(text: Any) -> str:
    """Markdown 表格单元格转义：竖线与换行。"""
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def escape_html_text(text: Any) -> str:
    """HTML 文本转义：& < > \" ' 五个特殊字符。"""
    return HTML_SPECIAL_RE.sub(lambda m: HTML_ESCAPE_MAP[m.group(0)], str(text))


def markdown_heading_parts(line: str) -> tuple[int, str] | None:
    """解析 markdown 标题行，返回 (层级, 标题文本)，非标题返回 None。"""
    match = MARKDOWN_HEADING_RE.match(line)
    if not match:
        return None
    return len(match.group(1)), match.group(2).strip()


def fingerprint_session(session: "DefenseSession",
                        qa_records: Sequence["QARecord"]) -> dict[str, Any]:
    """对答辩记录计算整体与逐条 SHA-256 指纹，供完整性复核。"""
    per_question = {
        rec.question_id: sha256_obj(rec.to_dict()) for rec in qa_records
    }
    blob = "|".join(per_question[key] for key in sorted(per_question))
    return {
        "algorithm": "SHA-256 over canonical JSON of each QA record",
        "record_count": len(qa_records),
        "per_question": per_question,
        "session_sha256": sha256_text(blob),
        "panel_sha256": sha256_obj([m.to_dict() for m in session.panel]),
        "question_count": len(session.questions),
        "answer_count": len(session.answers),
        "task_count": len(session.tasks),
    }


# ---------------------------------------------------------------------------
# 4. 闭环状态机、分类统计与各类校验的真实计算
# ---------------------------------------------------------------------------


def build_question_index(questions: Sequence[DefenseQuestion]
                         ) -> dict[str, DefenseQuestion]:
    """构建质疑索引；重复 id 或非法 id 抛错。"""
    index: dict[str, DefenseQuestion] = {}
    for question in questions:
        qid = question.identity
        if not QID_RE.match(qid):
            raise DefenseSchemaError(f"非法 question_id：{qid!r}")
        if qid in index:
            raise DefenseSchemaError(f"重复 question_id：{qid!r}")
        index[qid] = question
    return index


def build_answer_index(answers: Sequence[DefenseAnswer],
                       question_index: Mapping[str, DefenseQuestion] | None = None
                       ) -> dict[str, DefenseAnswer]:
    """构建答复索引；重复答复或孤儿答复抛错。"""
    index: dict[str, DefenseAnswer] = {}
    for answer in answers:
        qid = answer.identity
        if qid in index:
            raise DefenseSchemaError(f"同一质疑存在重复答复：{qid!r}")
        if question_index is not None and qid not in question_index:
            raise DefenseSchemaError(f"答复指向不存在的质疑：{qid!r}")
        index[qid] = answer
    return index


def build_task_index(tasks: Sequence[DefenseTask]) -> dict[str, DefenseTask]:
    """构建待办索引；重复 task_id 抛错。"""
    index: dict[str, DefenseTask] = {}
    for task in tasks:
        tid = task.identity
        if not TASK_ID_RE.match(tid):
            raise DefenseSchemaError(f"非法 task_id：{tid!r}")
        if tid in index:
            raise DefenseSchemaError(f"重复 task_id：{tid!r}")
        index[tid] = task
    return index


def build_panel_index(panel: Sequence[PanelMember]) -> dict[str, PanelMember]:
    """构建评委索引；重复 member_id 抛错。"""
    index: dict[str, PanelMember] = {}
    for member in panel:
        mid = member.identity
        if not QID_RE.match(mid):
            raise PanelValidationError(f"非法 member_id：{mid!r}")
        if mid in index:
            raise PanelValidationError(f"重复 member_id：{mid!r}")
        index[mid] = member
    return index


def classify_question(question: DefenseQuestion) -> str:
    """问题分类：优先采用合法 category 字段，否则按问题文本关键词推断。"""
    if question.category in QUESTION_CATEGORIES:
        return question.category
    text = question.question_text
    for category, keywords in CATEGORY_KEYWORDS:
        if any(word in text for word in keywords):
            return category
    return "other"


def transition_state(current: str, target: str,
                     table: Mapping[str, frozenset[str]] | None = None) -> str:
    """闭环状态机核心：校验一次转移是否合法，返回目标状态，非法即抛错。"""
    rules = VALID_TRANSITIONS if table is None else table
    if current not in rules:
        raise StateTransitionError(f"未知当前状态 {current!r}")
    if target not in rules[current]:
        raise StateTransitionError(
            f"非法状态转移 {current!r} -> {target!r}")
    return target


def derive_closure_state(question: DefenseQuestion,
                         answer: DefenseAnswer | None,
                         task: DefenseTask | None
                         ) -> tuple[str, list[list[str]]]:
    """根据答复与待办推导一条质疑的闭环终态与合法转移时间线。

    answered 且经核实推进到 closed；task/deferred 记为跟踪中（只有登记到
    跟踪文件才推进到 tracked）；无有效答复落到 unanswered，保持未闭环。
    """
    timeline: list[list[str]] = []
    state = "raised"

    def step(target: str, event: str) -> None:
        nonlocal state
        new_state = transition_state(state, target)
        timeline.append([state, new_state, event])
        state = new_state

    if answer is None or not answer.response_text.strip() \
            or answer.status not in ANSWER_STATUSES:
        step("unanswered", "no_valid_response")
        return state, timeline

    if answer.status == "answered":
        step("answered", "answer_provided")
        step("closed", "answer_verified")
    elif answer.status == "task":
        step("task", "deferred_to_action_item")
        if task is not None and task.is_tracked:
            step("tracked", "task_registered_in_task_file")
    elif answer.status == "deferred":
        step("deferred", "deferred_for_followup")
        if task is not None and task.is_tracked:
            step("tracked", "task_registered_in_task_file")
    else:
        step("withdrawn", "question_withdrawn")
        step("closed", "withdrawal_recorded")
    return state, timeline


def validate_basis(answer: DefenseAnswer,
                   question: DefenseQuestion) -> list[str]:
    """依据校验：要求依据时 basis 与证据引用齐备，引用格式合法。"""
    issues: list[str] = []
    if question.basis_required:
        if len(answer.basis.strip()) < MIN_BASIS_CHARS:
            issues.append("要求依据但依据缺失或过短")
        if not answer.evidence_refs:
            issues.append("要求依据但缺证据引用")
    for reference in answer.evidence_refs:
        if not EVIDENCE_REF_RE.match(str(reference)):
            issues.append(f"证据引用含非法字符：{reference!r}")
    return issues


def build_qa_records(session: DefenseSession) -> list[QARecord]:
    """把问题、答复、待办、评委绑定成完整的问答记录（六字段 schema）。

    每条记录调用闭环状态机生成终态与时间线，并汇总 schema / 依据 / 答复人
    方面的问题。答复正文一律来自输入，程序绝不生成。
    """
    question_index = build_question_index(session.questions)
    answer_index = build_answer_index(session.answers, question_index)
    task_index = build_task_index(session.tasks)
    panel_index = build_panel_index(session.panel)
    records: list[QARecord] = []
    for question in session.questions:
        answer = answer_index.get(question.question_id)
        task = task_index.get(answer.task_id) \
            if answer is not None and answer.task_id else None
        state, timeline = derive_closure_state(question, answer, task)
        asker = panel_index.get(question.asker_id)
        record = QARecord(
            question_id=question.question_id,
            asker=asker.name if asker is not None else question.asker_id,
            question=question.question_text,
            answer=answer.response_text if answer is not None else "",
            basis=answer.basis if answer is not None else "",
            status=answer.status if answer is not None else "",
            closure_state=state,
            category=classify_question(question),
            severity=question.severity,
            responder=answer.responder if answer is not None else "",
            responded_at=answer.responded_at if answer is not None else "",
            task_id=answer.task_id if answer is not None else "",
            evidence_refs=list(answer.evidence_refs) if answer is not None else [],
            timeline=timeline,
        )
        issues: list[str] = []
        if answer is None:
            issues.append("该质疑缺少答复记录")
        else:
            issues.extend(validate_basis(answer, question))
            if not answer.responder.strip():
                issues.append("答复人缺失（答复不得由程序代填）")
        if asker is None:
            issues.append("提问人不在评委名单中")
        record.issues = issues
        records.append(record)
    return records


def detect_unanswered(qa_records: Sequence[QARecord]) -> list[str]:
    """未答复检测：终态为未闭环、答复为空或状态非法的质疑全部列出。"""
    result: list[str] = []
    for record in qa_records:
        if (record.is_unanswered
                or record.status not in ANSWER_STATUSES
                or not record.answer.strip()):
            result.append(record.question_id)
    return result


def compute_response_rate(qa_records: Sequence[QARecord]) -> dict[str, Any]:
    """答复率与闭环率：全部由记录计数推导，取值受 [0,1] 约束。"""
    total = len(qa_records)
    with_response = sum(1 for r in qa_records if r.answer.strip())
    answered = sum(1 for r in qa_records if r.status == "answered")
    followup = sum(1 for r in qa_records if r.status in {"task", "deferred"})
    closed = sum(1 for r in qa_records if r.is_closed)
    unanswered = len(detect_unanswered(qa_records))
    response_rate = with_response / total if total else 0.0
    closure_rate = closed / total if total else 0.0
    return {
        "total": total,
        "with_response": with_response,
        "answered": answered,
        "task_or_deferred": followup,
        "closed": closed,
        "unanswered": unanswered,
        "response_rate": round(response_rate, 6),
        "closure_rate": round(closure_rate, 6),
        "all_bounded": (total == 0
                        or (0.0 <= response_rate <= 1.0
                            and 0.0 <= closure_rate <= 1.0)),
    }


def compute_classification_stats(qa_records: Sequence[QARecord]
                                 ) -> tuple[dict[str, ClassificationStat],
                                            dict[str, Any]]:
    """按类别聚合统计，并给出可复算的汇总量。"""
    buckets: dict[str, ClassificationStat] = {}
    total = len(qa_records)
    for record in qa_records:
        stat = buckets.setdefault(
            record.category, ClassificationStat(category=record.category))
        stat.count += 1
        if record.status == "answered":
            stat.answered += 1
        elif record.status == "task":
            stat.task += 1
        elif record.status == "deferred":
            stat.deferred += 1
        if record.is_unanswered:
            stat.unanswered += 1
        if record.severity == "high":
            stat.high_severity += 1
    for stat in buckets.values():
        stat.ratio = round(stat.count / total, 6) if total else 0.0
    summary = {
        "total": total,
        "category_count": len(buckets),
        "high_severity_total": sum(s.high_severity for s in buckets.values()),
        "categories": sorted(buckets),
        "count_sum": sum(s.count for s in buckets.values()),
        "ratio_sum": round(sum(s.ratio for s in buckets.values()), 6),
    }
    return buckets, summary


def validate_qa_schema(qa_records: Sequence[QARecord]) -> dict[str, Any]:
    """问答六字段 schema 校验：编号/提问人/问题/答复/依据/状态齐全且达标。"""
    labels = (
        ("question_id", "编号"), ("asker", "提问人"), ("question", "问题"),
        ("answer", "答复"), ("basis", "依据"), ("status", "状态"),
    )
    issues: list[str] = []
    for record in qa_records:
        for field, label in labels:
            if not str(getattr(record, field)).strip():
                issues.append(f"{record.question_id}: 缺{label}")
        if len(record.question.strip()) < MIN_QUESTION_CHARS:
            issues.append(f"{record.question_id}: 问题文本过短")
        if len(record.answer.strip()) < MIN_RESPONSE_CHARS:
            issues.append(f"{record.question_id}: 答复文本过短")
        if record.status not in ANSWER_STATUSES:
            issues.append(f"{record.question_id}: 状态非法 {record.status!r}")
    return {"issues": issues, "ok": not issues, "checked": len(qa_records),
            "required_fields": [label for _, label in labels]}


def validate_task_tracking(tasks: Sequence[DefenseTask],
                           qa_records: Sequence[QARecord]) -> dict[str, Any]:
    """待办跟踪校验：登记到跟踪文件、有责任人/截止日、与待办状态互为对应。"""
    issues: list[str] = []
    qa_by_id = {r.question_id: r for r in qa_records}
    task_ids = {t.task_id for t in tasks}
    for task in tasks:
        if not task.is_tracked:
            issues.append(f"{task.task_id} 未登记到 {TRACK_TARGET}")
        if not task.owner.strip():
            issues.append(f"{task.task_id} 缺责任人")
        if not task.due_date.strip():
            issues.append(f"{task.task_id} 缺截止日期")
        if task.question_id not in qa_by_id:
            issues.append(f"{task.task_id} 指向不存在的质疑")
        if task.status not in TASK_STATUSES:
            issues.append(f"{task.task_id} 状态非法")
    for record in qa_records:
        if record.status in {"task", "deferred"}:
            if not record.task_id:
                issues.append(f"{record.question_id} 待办状态缺 task_id")
            elif record.task_id not in task_ids:
                issues.append(f"{record.question_id} 的 task_id 无对应待办")
        if record.task_id and record.status not in {"task", "deferred"}:
            issues.append(f"{record.question_id} 非待办状态却带 task_id")
    return {
        "issues": issues,
        "ok": not issues,
        "task_total": len(tasks),
        "tracked_count": sum(1 for t in tasks if t.is_tracked),
        "tracked_target": TRACK_TARGET,
    }


def validate_panel(panel: Sequence[PanelMember],
                   questions: Sequence[DefenseQuestion]) -> dict[str, Any]:
    """评委信息校验：人数、主席唯一、角色/邮箱合法、出席一致、提问人可追溯。"""
    issues: list[str] = []
    if len(panel) < MIN_PANEL_MEMBERS:
        issues.append(f"评委人数 {len(panel)} 少于下限 {MIN_PANEL_MEMBERS}")
    chair_count = sum(1 for m in panel if m.is_chair)
    if chair_count != 1:
        issues.append(f"主席人数 {chair_count}，要求恰好 1 名")
    ids = [m.member_id for m in panel]
    if len(ids) != len(set(ids)):
        issues.append("评委 member_id 存在重复")
    panel_ids = set(ids)
    for member in panel:
        if not QID_RE.match(member.member_id):
            issues.append(f"评委 member_id 非法：{member.member_id!r}")
        if len(member.name.strip()) < MIN_NAME_CHARS:
            issues.append(f"评委 {member.member_id} 姓名为空")
        if member.role not in ROLES:
            issues.append(f"评委 {member.member_id} 角色非法")
        if not validate_email(member.email):
            issues.append(f"评委 {member.member_id} 邮箱格式非法")
        if not member.attend:
            issues.append(f"评委 {member.member_id} 标记未出席")
    for question in questions:
        if question.asker_id not in panel_ids:
            issues.append(f"质疑 {question.question_id} 提问人不在评委名单")
    return {
        "issues": issues,
        "ok": not issues,
        "member_count": len(panel),
        "chair_count": chair_count,
        "panel_ids": sorted(panel_ids),
        "min_members": MIN_PANEL_MEMBERS,
    }


def validate_defense_date(session: DefenseSession) -> dict[str, Any]:
    """答辩日期与版本校验：日期可解析、落在参考窗口内、版本号合法。"""
    issues: list[str] = []
    try:
        defense = parse_date(session.defense_date)
    except ValueError:
        issues.append(f"答辩日期非法：{session.defense_date!r}")
        defense = None
    reference_raw = session.reference_date or session.defense_date
    try:
        reference = parse_date(reference_raw)
    except ValueError:
        issues.append(f"参考日期非法：{reference_raw!r}")
        reference = None
    within = False
    if defense is not None and reference is not None:
        within = is_date_within_range(defense, reference)
        if not within:
            issues.append("答辩日期超出参考日允许窗口")
    if not VERSION_RE.match(session.proposal_version):
        issues.append(f"proposal_version 非法：{session.proposal_version!r}")
    return {
        "issues": issues,
        "ok": not issues,
        "defense_day": defense.isoformat() if defense else "",
        "reference_day": reference.isoformat() if reference else "",
        "within_range": within,
        "version": session.proposal_version,
    }


def validate_date_consistency(session: DefenseSession,
                              qa_records: Sequence[QARecord]) -> dict[str, Any]:
    """时序校验：答复不得早于答辩日，待办截止日不得早于答辩日。"""
    issues: list[str] = []
    try:
        defense = parse_date(session.defense_date)
    except ValueError:
        return {"issues": ["答辩日期无法解析，时序校验跳过"],
                "ok": False, "checked": 0, "defense_day": ""}
    checked = 0
    for record in qa_records:
        if record.responded_at:
            try:
                responded = parse_date(record.responded_at)
                checked += 1
                if days_between(defense, responded) < 0:
                    issues.append(f"{record.question_id} 答复日期早于答辩日")
            except ValueError:
                issues.append(f"{record.question_id} 答复日期非法")
    for task in session.tasks:
        if task.due_date:
            try:
                due = parse_date(task.due_date)
                checked += 1
                if days_between(defense, due) < 0:
                    issues.append(f"{task.task_id} 截止日期早于答辩日")
            except ValueError:
                issues.append(f"{task.task_id} 截止日期非法")
    return {"issues": issues, "ok": not issues, "checked": checked,
            "defense_day": defense.isoformat()}


def validate_state_timelines(qa_records: Sequence[QARecord]) -> dict[str, Any]:
    """校验每条记录的状态转移时间线：每步合法、终态与末步一致。"""
    issues: list[str] = []
    checked = 0
    for record in qa_records:
        for step in record.timeline:
            if len(step) != 3:
                issues.append(f"{record.question_id} 时间线步长异常")
                continue
            frm, to, _event = step
            try:
                transition_state(frm, to)
                checked += 1
            except StateTransitionError:
                issues.append(f"{record.question_id} 非法转移 {frm}->{to}")
        if record.timeline and record.timeline[-1][1] != record.closure_state:
            issues.append(f"{record.question_id} 终态与末步不一致")
    return {"issues": issues, "ok": not issues,
            "transitions_checked": checked, "total_records": len(qa_records)}


def compute_defense_outcome(qa_records: Sequence[QARecord],
                            panel_validation: Mapping[str, Any],
                            date_validation: Mapping[str, Any],
                            task_validation: Mapping[str, Any],
                            rate: Mapping[str, Any]) -> dict[str, Any]:
    """结论明确：由未答复计数、跟踪项计数与三项前置校验推导结构化判定。

    verdict 只可能是三个枚举值之一，且完全由计数/布尔结果决定，
    不写死任何通过或否定的结论性文字。
    """
    unanswered = int(rate.get("unanswered", 0))
    followups = sum(1 for r in qa_records
                    if r.closure_state in {"task", "deferred", "tracked"})
    closed = int(rate.get("closed", 0))
    prerequisites_ok = (bool(panel_validation.get("ok"))
                        and bool(date_validation.get("ok"))
                        and bool(task_validation.get("ok")))
    if unanswered > 0 or not prerequisites_ok:
        verdict = VERDICT_INCOMPLETE
    elif followups > 0:
        verdict = VERDICT_WITH_TASKS
    else:
        verdict = VERDICT_ALL_CLOSED
    return {
        "verdict": verdict,
        "verdict_label": VERDICT_LABELS[verdict],
        "total_questions": len(qa_records),
        "closed_count": closed,
        "followup_count": followups,
        "unanswered_count": unanswered,
        "requires_followup": followups > 0 or unanswered > 0,
        "panel_ok": bool(panel_validation.get("ok")),
        "date_ok": bool(date_validation.get("ok")),
        "task_ok": bool(task_validation.get("ok")),
        "basis": "由逐条闭环状态、未答复计数与评委/日期/待办校验结果推导",
    }


def build_bundle(session: DefenseSession, qa_records: Sequence[QARecord],
                 class_stats: Mapping[str, ClassificationStat],
                 class_summary: Mapping[str, Any],
                 outcome: Mapping[str, Any], rate: Mapping[str, Any],
                 panel_validation: Mapping[str, Any],
                 date_validation: Mapping[str, Any],
                 date_consistency: Mapping[str, Any],
                 qa_schema: Mapping[str, Any],
                 task_validation: Mapping[str, Any],
                 timeline_validation: Mapping[str, Any],
                 fingerprint: Mapping[str, Any],
                 unanswered: Sequence[str]) -> dict[str, Any]:
    """把一次运行的全部真实计算结果打包，供各格式渲染器共用。"""
    return {
        "session": session,
        "qa_records": list(qa_records),
        "class_stats": dict(class_stats),
        "class_summary": dict(class_summary),
        "outcome": dict(outcome),
        "rate": dict(rate),
        "panel_validation": dict(panel_validation),
        "date_validation": dict(date_validation),
        "date_consistency": dict(date_consistency),
        "qa_schema": dict(qa_schema),
        "task_validation": dict(task_validation),
        "timeline_validation": dict(timeline_validation),
        "fingerprint": dict(fingerprint),
        "unanswered": list(unanswered),
    }


# ---------------------------------------------------------------------------
# 5. 输入装载（缺输入由框架阻塞，绝不兜底造假数据）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """读取可被 config.json / ctx.config_value 覆盖的方法学参数。"""
    return {
        "min_panel_members": int(ctx.config_value(
            "min_panel_members", MIN_PANEL_MEMBERS)),
        "min_response_chars": int(ctx.config_value(
            "min_response_chars", MIN_RESPONSE_CHARS)),
        "min_basis_chars": int(ctx.config_value(
            "min_basis_chars", MIN_BASIS_CHARS)),
        "max_future_days": int(ctx.config_value(
            "max_future_days", MAX_FUTURE_DAYS)),
        "max_past_days": int(ctx.config_value(
            "max_past_days", MAX_PAST_DAYS)),
        "reference_date": str(ctx.config_value(
            "reference_date", DEFAULT_REFERENCE_DATE)),
    }


def coerce_panel(item: Any, index: int) -> PanelMember:
    """解析一名评委并做基础 schema 校验。"""
    if not isinstance(item, Mapping):
        raise DefenseSchemaError(f"panel[{index}] 不是对象")
    member = PanelMember.from_dict(item)
    if not QID_RE.match(member.member_id):
        raise DefenseSchemaError(f"panel[{index}] member_id 非法")
    if not member.name.strip():
        raise DefenseSchemaError(f"panel[{index}] 姓名为空")
    if member.role not in ROLES:
        raise DefenseSchemaError(f"panel[{index}] 角色非法")
    return member


def coerce_question(item: Any, index: int) -> DefenseQuestion:
    """解析一条质疑并做基础 schema 校验。"""
    if not isinstance(item, Mapping):
        raise DefenseSchemaError(f"questions[{index}] 不是对象")
    question = DefenseQuestion.from_dict(item)
    if not QID_RE.match(question.question_id):
        raise DefenseSchemaError(f"questions[{index}] question_id 非法")
    if len(normalize_whitespace(question.question_text)) < MIN_QUESTION_CHARS:
        raise DefenseSchemaError(f"questions[{index}] 问题文本过短")
    if question.severity not in SEVERITIES:
        raise DefenseSchemaError(f"questions[{index}] 严重度非法")
    return question


def coerce_answer(item: Any, index: int) -> DefenseAnswer:
    """解析一条答复并做基础 schema 校验（正文不在此生成）。"""
    if not isinstance(item, Mapping):
        raise DefenseSchemaError(f"answers[{index}] 不是对象")
    answer = DefenseAnswer.from_dict(item)
    if not QID_RE.match(answer.question_id):
        raise DefenseSchemaError(f"answers[{index}] question_id 非法")
    if answer.status not in ANSWER_STATUSES:
        raise DefenseSchemaError(f"answers[{index}] 状态非法")
    return answer


def coerce_task(item: Any, index: int) -> DefenseTask:
    """解析一条待办并做基础 schema 校验。"""
    if not isinstance(item, Mapping):
        raise DefenseSchemaError(f"tasks[{index}] 不是对象")
    task = DefenseTask.from_dict(item)
    if not TASK_ID_RE.match(task.task_id):
        raise DefenseSchemaError(f"tasks[{index}] task_id 非法")
    return task


def load_payload(ctx: Any) -> DefenseSession:
    """装载 012_input.json，构造完整数据集；自检模式校验合成声明。"""
    raw = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(raw, Mapping):
        raise DefenseSchemaError("012_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if not bool(raw.get("synthetic")):
            raise DefenseSchemaError("自检材料必须标注 synthetic=true")
        notice = str(raw.get("notice", ""))
        if "SYNTHETIC" not in notice.upper():
            raise DefenseSchemaError("自检材料缺少 SYNTHETIC 声明")

    raw_panel = raw.get("panel", [])
    raw_questions = raw.get("questions", [])
    raw_answers = raw.get("answers", [])
    raw_tasks = raw.get("tasks", [])
    for name, value in (("panel", raw_panel), ("questions", raw_questions),
                        ("answers", raw_answers), ("tasks", raw_tasks)):
        if not isinstance(value, list):
            raise DefenseSchemaError(f"{name} 必须是数组")
    panel = [coerce_panel(x, i) for i, x in enumerate(raw_panel)]
    questions = [coerce_question(x, i) for i, x in enumerate(raw_questions)]
    answers = [coerce_answer(x, i) for i, x in enumerate(raw_answers)]
    tasks = [coerce_task(x, i) for i, x in enumerate(raw_tasks)]
    if not questions:
        raise DefenseSchemaError("质疑清单为空，无法记录答辩")
    if not panel:
        raise DefenseSchemaError("评委名单为空")

    origin = DATA_ORIGIN_SYNTHETIC if ctx.is_selftest else DATA_ORIGIN_REAL
    session = DefenseSession(
        proposal_version=str(raw.get("proposal_version", "")),
        defense_date=str(raw.get("defense_date", "")),
        reference_date=str(raw.get("reference_date", "")),
        venue=str(raw.get("venue", "")),
        session_note=str(raw.get("session_note", "")),
        panel=panel,
        questions=questions,
        answers=answers,
        tasks=tasks,
        data_origin=origin,
        notice=str(raw.get("notice", "")),
    )
    session.config = effective_config(ctx)
    return session


# ---------------------------------------------------------------------------
# 6. 多格式产物渲染（同一份真实记录，渲染为 md/json/csv/jsonl/txt/html）
# ---------------------------------------------------------------------------


def render_qa_csv_rows(qa_records: Sequence[QARecord]
                       ) -> list[dict[str, Any]]:
    """问答明细 CSV 行（含六字段与闭环扩展）。"""
    return [{
        "question_id": r.question_id,
        "asker": r.asker,
        "question": r.question,
        "answer": r.answer,
        "basis": r.basis,
        "status": r.status,
        "closure_state": r.closure_state,
        "category": r.category,
        "severity": r.severity,
        "responder": r.responder,
        "responded_at": r.responded_at,
        "task_id": r.task_id,
        "evidence_ref_count": len(r.evidence_refs),
        "issue_count": r.issue_count,
    } for r in qa_records]


def render_qa_jsonl_rows(qa_records: Sequence[QARecord]
                         ) -> list[dict[str, Any]]:
    """问答明细 JSONL 行（完整 to_dict，含状态转移时间线）。"""
    return [r.to_dict() for r in qa_records]


def render_class_rows(class_stats: Mapping[str, ClassificationStat]
                      ) -> list[dict[str, Any]]:
    """分类统计 CSV 行。"""
    return [class_stats[key].to_dict() for key in sorted(class_stats)]


def render_task_rows(tasks: Sequence[DefenseTask]) -> list[dict[str, Any]]:
    """待办跟踪 CSV 行。"""
    return [{
        "task_id": t.task_id,
        "question_id": t.question_id,
        "description": t.description,
        "owner": t.owner,
        "due_date": t.due_date,
        "tracked_in": t.tracked_in,
        "status": t.status,
    } for t in tasks]


def render_panel_rows(panel: Sequence[PanelMember]) -> list[dict[str, Any]]:
    """评委名单 CSV 行。"""
    return [{
        "member_id": m.member_id,
        "name": m.name,
        "role": m.role,
        "affiliation": m.affiliation,
        "expertise": m.expertise,
        "email": m.email,
        "attend": int(m.attend),
    } for m in panel]


def render_dataset_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """主结构化 JSON：完整数据集 + 全部真实计算报告。"""
    session: DefenseSession = bundle["session"]
    payload = {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "generated_at": io.utc_now_iso(),
        "dataset": session.to_dict(),
        "qa_records": [r.to_dict() for r in bundle["qa_records"]],
        "outcome": bundle["outcome"],
        "rate": bundle["rate"],
        "classification": {k: v.to_dict()
                           for k, v in bundle["class_stats"].items()},
        "classification_summary": bundle["class_summary"],
        "panel_validation": bundle["panel_validation"],
        "date_validation": bundle["date_validation"],
        "date_consistency": bundle["date_consistency"],
        "qa_schema": bundle["qa_schema"],
        "task_validation": bundle["task_validation"],
        "timeline_validation": bundle["timeline_validation"],
        "fingerprint": bundle["fingerprint"],
        "unanswered": bundle["unanswered"],
    }
    return payload


def render_classification_payload(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """分类统计 JSON。"""
    payload = {
        "algorithm": "group by question category; counts recomputable from CSV",
        "summary": bundle["class_summary"],
        "categories": {k: v.to_dict()
                       for k, v in bundle["class_stats"].items()},
        "verdict_input": {
            "unanswered": bundle["rate"]["unanswered"],
            "followup_count": bundle["outcome"]["followup_count"],
        },
    }
    return payload


def render_verification_payload(bundle: Mapping[str, Any],
                                config: Mapping[str, Any],
                                cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录：如实写出各校验层级、判定依据与自测成绩。"""
    payload = {
        "data_origin": bundle["session"].data_origin,
        "notice": bundle["session"].notice,
        "config": dict(config),
        "outcome": bundle["outcome"],
        "rate": bundle["rate"],
        "unanswered": bundle["unanswered"],
        "panel_validation": bundle["panel_validation"],
        "date_validation": bundle["date_validation"],
        "date_consistency": bundle["date_consistency"],
        "qa_schema": bundle["qa_schema"],
        "task_validation": bundle["task_validation"],
        "timeline_validation": bundle["timeline_validation"],
        "self_test_total": len(cases),
        "self_test_passed": sum(1 for c in cases if c["passed"]),
        "statement": "本地 schema/状态机/日期校验不等于评委已认可；"
                     "答复正文与依据均来自输入材料，程序不代答",
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测结果 JSON。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": [dict(c) for c in cases],
    }


def render_tasks_markdown(session: DefenseSession,
                          qa_records: Sequence[QARecord],
                          task_validation: Mapping[str, Any]) -> str:
    """待办跟踪明细：把每条待办与其质疑、跟踪文件、责任人对应起来。"""
    by_id = {r.question_id: r for r in qa_records}
    lines: list[str] = []
    lines.append(f"# 012 答辩待办跟踪明细（对应 {TRACK_TARGET}）")
    lines.append("")
    lines.append(f"- 答辩日期：{session.defense_date}")
    lines.append(f"- 数据来源：{session.data_origin}")
    lines.append(f"- 跟踪校验通过：{'是' if task_validation['ok'] else '否'}")
    lines.append(f"- 已登记待办：{task_validation['tracked_count']}"
                 f"/{task_validation['task_total']}")
    lines.append("")
    lines.append("> 待办由答辩现场记录产生，程序只做登记、绑定与闭环跟踪，"
                 "不替任何人完成待办。")
    lines.append("")
    rows = []
    for task in session.tasks:
        record = by_id.get(task.question_id)
        rows.append([
            task.task_id, task.question_id,
            record.category if record else "", task.description,
            task.owner, task.due_date, task.tracked_in, task.status,
        ])
    lines.append(io.markdown_table(
        ["待办", "质疑", "类别", "说明", "责任人", "截止日期", "跟踪文件", "状态"],
        rows))
    lines.append("")
    if task_validation["issues"]:
        lines.append("## 跟踪校验问题")
        lines.append("")
        for issue in task_validation["issues"]:
            lines.append(f"- {issue}")
        lines.append("")
    return "\n".join(lines)


def render_plain_text(bundle: Mapping[str, Any],
                      checks: Sequence[Check]) -> str:
    """纯文本渲染：不依赖 markdown 表格，便于纯文本环境复核。"""
    session: DefenseSession = bundle["session"]
    lines: list[str] = []
    lines.append("012 开题答辩问答记录（纯文本）")
    lines.append(f"版本: {session.proposal_version}  日期: {session.defense_date}")
    lines.append(f"场地: {session.venue}")
    lines.append(f"数据来源: {session.data_origin}")
    lines.append(f"验收标准: {spec_of(STEP_NUM).acceptance}")
    lines.append(f"答辩判定: {bundle['outcome']['verdict']} / "
                 f"{bundle['outcome']['verdict_label']}")
    lines.append("")
    lines.append("== 逐条问答 ==")
    for record in bundle["qa_records"]:
        lines.append(f"[{record.question_id}] 提问人={record.asker} "
                     f"类别={record.category} 严重度={record.severity}")
        lines.append(f"  问题: {record.question}")
        lines.append(f"  答复: {record.answer}")
        lines.append(f"  依据: {record.basis}")
        lines.append(f"  状态: {record.status} / 闭环={record.closure_state}")
        lines.append(f"  时间线: {' -> '.join(t[1] for t in record.timeline)}")
        lines.append("")
    lines.append("== 分类统计 ==")
    for key in sorted(bundle["class_stats"]):
        stat = bundle["class_stats"][key]
        lines.append(f"  {key}: count={stat.count} answered={stat.answered} "
                     f"task={stat.task} deferred={stat.deferred} "
                     f"high={stat.high_severity} ratio={stat.ratio}")
    lines.append("")
    lines.append("== 验收断言 ==")
    for check in checks:
        lines.append(f"  {'PASS' if check.passed else 'FAIL'} {check.name}: {check.detail}")
    return "\n".join(lines) + "\n"


def render_html_fragment(bundle: Mapping[str, Any],
                         checks: Sequence[Check]) -> str:
    """HTML 片段渲染：转义全部文本，生成可由浏览器打开的静态表格页。"""
    session: DefenseSession = bundle["session"]
    esc = escape_html_text
    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append("<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">")
    parts.append(f"<title>{esc('012 开题答辩问答记录')}</title></head><body>")
    parts.append(f"<h1>{esc('012 开题答辩问答记录')}</h1>")
    parts.append(f"<p>版本: {esc(session.proposal_version)} ／ "
                 f"日期: {esc(session.defense_date)} ／ "
                 f"数据来源: {esc(session.data_origin)}</p>")
    parts.append(f"<p>验收标准: {esc(spec_of(STEP_NUM).acceptance)}</p>")
    parts.append(f"<p>答辩判定: {esc(bundle['outcome']['verdict'])} ／ "
                 f"{esc(bundle['outcome']['verdict_label'])}</p>")
    parts.append("<h2>逐条问答</h2>")
    parts.append("<table border=\"1\"><tr>"
                 "<th>编号</th><th>提问人</th><th>问题</th><th>答复</th>"
                 "<th>依据</th><th>状态</th><th>闭环</th><th>类别</th></tr>")
    for record in bundle["qa_records"]:
        parts.append("<tr>" + "".join(
            f"<td>{esc(value)}</td>" for value in (
                record.question_id, record.asker, record.question,
                record.answer, record.basis, record.status,
                record.closure_state, record.category)) + "</tr>")
    parts.append("</table>")
    parts.append("<h2>分类统计</h2>")
    parts.append("<table border=\"1\"><tr><th>类别</th><th>数量</th>"
                 "<th>已答复</th><th>待办</th><th>暂缓</th><th>高严重度</th></tr>")
    for key in sorted(bundle["class_stats"]):
        stat = bundle["class_stats"][key]
        parts.append("<tr>" + "".join(
            f"<td>{esc(value)}</td>" for value in (
                stat.category, stat.count, stat.answered, stat.task,
                stat.deferred, stat.high_severity)) + "</tr>")
    parts.append("</table>")
    parts.append("<h2>验收断言</h2>")
    parts.append("<ul>")
    for check in checks:
        parts.append(f"<li>{esc(check.name)}: "
                     f"{esc('通过' if check.passed else '未通过')} "
                     f"— {esc(check.detail)}</li>")
    parts.append("</ul>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def render_markdown(bundle: Mapping[str, Any],
                    checks: Sequence[Check]) -> str:
    """主产物 012_defense_qa.md 全文：逐条问答、分类、校验、判定与断言表。"""
    session: DefenseSession = bundle["session"]
    lines: list[str] = []
    lines.append("# 012 开题答辩 · 质疑与回应记录")
    lines.append("")
    lines.append(f"- 报告版本：{session.proposal_version}")
    lines.append(f"- 答辩日期：{session.defense_date}")
    lines.append(f"- 参考日期：{session.reference_date}")
    lines.append(f"- 场地：{session.venue}")
    lines.append(f"- 生成时间（UTC）：{io.utc_now_iso()}")
    lines.append(f"- 数据来源：{session.data_origin}")
    if session.notice:
        lines.append(f"- 数据声明：{session.notice}")
    if session.session_note:
        lines.append(f"- 现场说明：{session.session_note}")
    lines.append("")
    lines.append("> 本文件由程序渲染。评委问题、答复正文、依据、答复人与时间均来自"
                 "输入材料；程序只做 schema 绑定、闭环状态机、分类统计、日期/评委校验"
                 "与多格式渲染，绝不代替任何人作答。本地校验不等于评委已认可。")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")

    outcome = bundle["outcome"]
    lines.append("## 1. 答辩判定（由闭环计数推导）")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["判定枚举", outcome["verdict"]],
         ["判定说明", outcome["verdict_label"]],
         ["质疑总数", outcome["total_questions"]],
         ["已闭环", outcome["closed_count"]],
         ["待跟踪", outcome["followup_count"]],
         ["未答复", outcome["unanswered_count"]],
         ["评委校验", "通过" if outcome["panel_ok"] else "未通过"],
         ["日期校验", "通过" if outcome["date_ok"] else "未通过"],
         ["待办校验", "通过" if outcome["task_ok"] else "未通过"],
         ["判定依据", outcome["basis"]]],
    ))
    lines.append("")

    lines.append("## 2. 评委名单")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "姓名", "角色", "单位", "专长", "邮箱", "出席"],
        [[m.member_id, m.name, m.role, m.affiliation, m.expertise,
          m.email, "是" if m.attend else "否"] for m in session.panel],
    ))
    lines.append("")

    lines.append("## 3. 逐条问答记录（编号/提问人/问题/答复/依据/状态）")
    lines.append("")
    for record in bundle["qa_records"]:
        lines.append(f"### {record.question_id} · {record.category} · "
                     f"{record.severity}")
        lines.append("")
        lines.append(io.markdown_table(
            ["字段", "内容"],
            [["提问人", record.asker],
             ["问题", record.question],
             ["答复", record.answer],
             ["依据", record.basis],
             ["状态", record.status],
             ["闭环状态", record.closure_state],
             ["答复人", record.responder],
             ["答复时间", record.responded_at],
             ["待办", record.task_id or "无"],
             ["证据引用", ", ".join(record.evidence_refs) or "无"],
             ["状态转移", " → ".join(t[1] for t in record.timeline) or "无"],
             ["校验问题", "; ".join(record.issues) or "无"]],
        ))
        lines.append("")

    lines.append("## 4. 问题分类统计")
    lines.append("")
    summary = bundle["class_summary"]
    lines.append(f"- 类别数：{summary['category_count']}；"
                 f"高严重度质疑：{summary['high_severity_total']}；"
                 f"计数合计：{summary['count_sum']}")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别", "数量", "已答复", "待办", "暂缓", "未答复", "高严重度", "占比"],
        [[s.category, s.count, s.answered, s.task, s.deferred,
          s.unanswered, s.high_severity, s.ratio]
         for s in bundle["class_stats"].values()],
    ))
    lines.append("")

    lines.append("## 5. 待办跟踪")
    lines.append("")
    lines.append(io.markdown_table(
        ["待办", "关联质疑", "说明", "责任人", "截止日期", "跟踪文件", "状态"],
        [[t.task_id, t.question_id, t.description, t.owner, t.due_date,
          t.tracked_in, t.status] for t in session.tasks],
    ))
    lines.append("")

    lines.append("## 6. 校验结果")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验", "通过", "问题"],
        [[name, "是" if bundle[key]["ok"] else "否",
          "; ".join(bundle[key]["issues"]) or "无"]
         for name, key in (
             ("评委信息", "panel_validation"),
             ("答辩日期", "date_validation"),
             ("日期时序", "date_consistency"),
             ("问答 schema", "qa_schema"),
             ("待办跟踪", "task_validation"),
             ("状态机时间线", "timeline_validation"))],
    ))
    lines.append("")

    lines.append("## 7. 验收标准程序化断言")
    lines.append("")
    lines.append(io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks]))
    lines.append("")
    lines.append("## 8. 产物与口径说明")
    lines.append("")
    lines.append("同一份记录另以 `.json` / `.csv` / `.jsonl` / `.txt` / `.html` 渲染，"
                 "待办单独列出跟踪明细。答复一律来自人工录入，程序不生成答复内容。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 7. 内嵌确定性自测：覆盖本模块全部关键函数与已知参考值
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

    def fixture_session() -> DefenseSession:
        panel = [
            PanelMember("P1", "评审甲", "chair", "本校", "自然语言处理",
                        "chair@example.edu", True),
            PanelMember("P2", "评审乙", "member", "本校", "机器学习",
                        "member2@example.edu", True),
            PanelMember("P3", "评审丙", "external", "外校", "信息抽取",
                        "ext@example.edu", True),
        ]
        questions = [
            DefenseQuestion("Q1", "P1", "低资源样本是否满足统计功效？",
                            "statistics", "high", "2026-01-22", "methods", True),
            DefenseQuestion("Q2", "P2", "增量创新点是否明确？",
                            "novelty", "high", "2026-01-22",
                            "expected_results", True),
            DefenseQuestion("Q3", "P3", "领域偏移如何保证外推？",
                            "methodology", "medium", "2026-01-22", "risks", True),
            DefenseQuestion("Q4", "P1", "伦理合规是否已规划？",
                            "ethics", "low", "2026-01-22", "risks", False),
        ]
        answers = [
            DefenseAnswer("Q1", "已用功效分析估算最小样本量并预留余量。",
                          "v2 方法章节功效分析段 & 预实验记录", "answered", "研究生",
                          "2026-01-22", ["v2:methods#power"], ""),
            DefenseAnswer("Q2", "需补逐点对比后闭环。",
                          "现场记录；待补对比表", "task", "研究生",
                          "2026-01-22", ["minutes:Q2"], "T1"),
            DefenseAnswer("Q3", "将增加跨领域留一法稳健性检验。",
                          "v2 风险章节稳健性段", "answered", "研究生",
                          "2026-01-22", ["v2:risk#loocv"], ""),
            DefenseAnswer("Q4", "数据来自公开许可语料。",
                          "v2 风险章节合规段", "answered", "研究生",
                          "2026-01-22", ["v2:risk#compliance"], ""),
        ]
        tasks = [
            DefenseTask("T1", "Q2", "补充逐点对比", "研究生",
                        "2026-02-15", TRACK_TARGET, "open"),
        ]
        return DefenseSession(
            proposal_version="v2", defense_date="2026-01-22",
            reference_date="2026-01-22", venue="会议室 A",
            session_note="答辩秘书现场录入，程序不代答。",
            panel=panel, questions=questions, answers=answers, tasks=tasks,
            data_origin=DATA_ORIGIN_SYNTHETIC, notice=SELFTEST_NOTICE,
        )

    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_MD,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b \n c "), "a b c"))
    cases.append(_case("sha256_abc_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_length", len(sha256_obj({"k": 1})), 64))
    cases.append(_case("sha256_obj_stable",
                       sha256_obj({"k": 1}), sha256_obj({"k": 1})))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("abc", "abc"), 0))
    cases.append(_case("normalized_similarity",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3 / 7, tolerance=1e-12))
    cases.append(_case("tokenize_mixed", tokenize("中文 NER"),
                       ["中", "文", "NER"]))
    cases.append(_case("normalize_tokens_lower", normalize_tokens("中文 NER"),
                       ["中", "文", "ner"]))
    cases.append(_case("escape_md_cell",
                       escape_md_cell("a|b\nc"), "a\\|b c"))
    cases.append(_case("escape_html_text",
                       escape_html_text("<a & b>"), "&lt;a &amp; b&gt;"))
    cases.append(_case("escape_html_quote",
                       escape_html_text("\"'"), "&quot;&#39;"))
    cases.append(_case("markdown_heading",
                       markdown_heading_parts("## Title"), (2, "Title")))
    cases.append(_case("markdown_non_heading",
                       markdown_heading_parts("plain text"), None))
    cases.append(_case("validate_email_good",
                       validate_email("a@example.edu"), True))
    cases.append(_case("validate_email_bad",
                       validate_email("not-an-email"), False))
    cases.append(_case("severity_high", severity_weight("high"), 3))
    cases.append(_case("severity_unknown", severity_weight("x"), 0))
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
    cases.append(_case("days_between_known",
                       days_between(date(2026, 1, 1), date(2026, 1, 22)), 21))
    cases.append(_case("date_within_range_true",
                       is_date_within_range(date(2026, 1, 22),
                                            date(2026, 1, 22)), True))
    cases.append(_case("date_within_range_false",
                       is_date_within_range(date(2030, 1, 22),
                                            date(2026, 1, 22)), False))

    session = fixture_session()
    cases.append(_case("classify_question_enum",
                       classify_question(session.questions[0]), "statistics"))
    cases.append(_case("classify_question_fallback",
                       classify_question(DefenseQuestion(
                           "QX", "P1", "该方法的统计功效如何？", "unknown",
                           "high", "2026-01-22", "methods", True)),
                       "statistics"))
    cases.append(_case("classify_question_other",
                       classify_question(DefenseQuestion(
                           "QY", "P1", "随便聊聊", "unknown", "low",
                           "2026-01-22", "", False)), "other"))
    cases.append(_case("transition_legal",
                       transition_state("raised", "answered"), "answered"))
    illegal_transition = False
    try:
        transition_state("closed", "answered")
    except StateTransitionError:
        illegal_transition = True
    cases.append(_case("transition_illegal_raises", illegal_transition, True))

    answered = session.answers[0]
    state_a, timeline_a = derive_closure_state(session.questions[0], answered, None)
    cases.append(_case("closure_answered_state", state_a, "closed"))
    cases.append(_case("closure_answered_steps", len(timeline_a), 2))
    cases.append(_case("closure_answered_last_event", timeline_a[-1][2],
                       "answer_verified"))
    task_answer = session.answers[1]
    task = session.tasks[0]
    state_t, timeline_t = derive_closure_state(session.questions[1],
                                               task_answer, task)
    cases.append(_case("closure_task_tracked_state", state_t, "tracked"))
    cases.append(_case("closure_task_steps", len(timeline_t), 2))
    state_n, timeline_n = derive_closure_state(session.questions[0], None, None)
    cases.append(_case("closure_no_answer_state", state_n, "unanswered"))
    cases.append(_case("closure_no_answer_steps", len(timeline_n), 1))

    qa_records = build_qa_records(session)
    cases.append(_case("qa_records_count", len(qa_records), 4))
    cases.append(_case("qa_records_first_asker", qa_records[0].asker, "评审甲"))
    cases.append(_case("qa_records_six_fields",
                       all(all(str(x).strip() for x in r.schema_six_fields)
                           for r in qa_records), True))
    cases.append(_case("qa_records_no_issues",
                       all(r.issue_count == 0 for r in qa_records), True))
    cases.append(_case("detect_unanswered_none",
                       detect_unanswered(qa_records), []))
    no_answer_records = build_qa_records(DefenseSession(
        proposal_version="v2", defense_date="2026-01-22",
        reference_date="2026-01-22", venue="A", session_note="",
        panel=session.panel, questions=session.questions,
        answers=session.answers[:3], tasks=session.tasks,
        data_origin=DATA_ORIGIN_SYNTHETIC, notice=SELFTEST_NOTICE))
    cases.append(_case("detect_unanswered_missing",
                       detect_unanswered(no_answer_records), ["Q4"]))

    rate = compute_response_rate(qa_records)
    cases.append(_case("rate_total", rate["total"], 4))
    cases.append(_case("rate_with_response", rate["with_response"], 4))
    cases.append(_case("rate_answered", rate["answered"], 3))
    cases.append(_case("rate_closed", rate["closed"], 3))
    cases.append(_case("rate_response_ratio", rate["response_rate"], 1.0))
    cases.append(_case("rate_closure_ratio", rate["closure_rate"], 0.75))
    cases.append(_case("rate_bounded", rate["all_bounded"], True))

    class_stats, class_summary = compute_classification_stats(qa_records)
    cases.append(_case("class_count_sum_matches_total",
                       class_summary["count_sum"], 4))
    cases.append(_case("class_category_count",
                       class_summary["category_count"], 4))
    cases.append(_case("class_high_severity",
                       class_summary["high_severity_total"], 2))
    cases.append(_case("class_novelty_task",
                       class_stats["novelty"].task, 1))
    cases.append(_case("class_empty_stats",
                       compute_classification_stats([])[1]["total"], 0))

    qa_schema = validate_qa_schema(qa_records)
    cases.append(_case("qa_schema_ok", qa_schema["ok"], True))
    cases.append(_case("qa_schema_required_fields",
                       qa_schema["required_fields"],
                       ["编号", "提问人", "问题", "答复", "依据", "状态"]))
    bad_basis = validate_basis(
        DefenseAnswer("Q9", "response", "", "answered", "r", "2026-01-22", [], ""),
        DefenseQuestion("Q9", "P1", "需要依据的问题？", "statistics", "high",
                        "2026-01-22", "methods", True))
    cases.append(_case("validate_basis_detects_missing", len(bad_basis) > 0, True))
    good_basis = validate_basis(session.answers[0], session.questions[0])
    cases.append(_case("validate_basis_good", good_basis, []))

    task_validation = validate_task_tracking(session.tasks, qa_records)
    cases.append(_case("task_tracking_ok", task_validation["ok"], True))
    cases.append(_case("task_tracked_count", task_validation["tracked_count"], 1))
    bad_task = [DefenseTask("T9", "Q2", "x", "研究生", "2026-02-15",
                            "elsewhere.md", "open")]
    cases.append(_case("task_tracking_detects_untracked",
                       validate_task_tracking(bad_task, qa_records)["ok"], False))

    panel_validation = validate_panel(session.panel, session.questions)
    cases.append(_case("panel_ok", panel_validation["ok"], True))
    cases.append(_case("panel_chair_count", panel_validation["chair_count"], 1))
    cases.append(_case("panel_min_members",
                       panel_validation["member_count"] >= MIN_PANEL_MEMBERS, True))
    no_chair = [PanelMember("P2", "评审乙", "member", "本校", "ML",
                            "b@example.edu", True)] * 3
    cases.append(_case("panel_detects_no_chair",
                       validate_panel(no_chair, session.questions)["ok"], False))

    date_validation = validate_defense_date(session)
    cases.append(_case("date_validation_ok", date_validation["ok"], True))
    cases.append(_case("date_within_range", date_validation["within_range"], True))
    date_consistency = validate_date_consistency(session, qa_records)
    cases.append(_case("date_consistency_ok", date_consistency["ok"], True))
    timeline_validation = validate_state_timelines(qa_records)
    cases.append(_case("timeline_validation_ok", timeline_validation["ok"], True))
    cases.append(_case("timeline_transitions_checked",
                       timeline_validation["transitions_checked"] > 0, True))

    outcome = compute_defense_outcome(
        qa_records, panel_validation, date_validation, task_validation, rate)
    cases.append(_case("outcome_verdict", outcome["verdict"],
                       VERDICT_WITH_TASKS))
    cases.append(_case("outcome_requires_followup",
                       outcome["requires_followup"], True))
    cases.append(_case("outcome_label_nonempty",
                       bool(outcome["verdict_label"]), True))
    incomplete = compute_defense_outcome(
        qa_records, panel_validation, date_validation, task_validation,
        {"unanswered": 1, "closed": 3})
    cases.append(_case("outcome_incomplete_on_unanswered",
                       incomplete["verdict"], VERDICT_INCOMPLETE))
    closed_slice = [r for r in qa_records if r.status == "answered"]
    all_closed = compute_defense_outcome(
        closed_slice, panel_validation, date_validation, task_validation,
        {"unanswered": 0, "closed": len(closed_slice)})
    cases.append(_case("outcome_all_closed",
                       all_closed["verdict"], VERDICT_ALL_CLOSED))

    fingerprint = fingerprint_session(session, qa_records)
    cases.append(_case("fingerprint_record_count",
                       fingerprint["record_count"], 4))
    cases.append(_case("fingerprint_stable",
                       fingerprint["session_sha256"],
                       fingerprint_session(session, qa_records)["session_sha256"]))
    cases.append(_case("fingerprint_keys",
                       sorted(fingerprint["per_question"]),
                       sorted(session.question_ids)))

    dup_question = False
    try:
        build_question_index([session.questions[0], session.questions[0]])
    except DefenseSchemaError:
        dup_question = True
    cases.append(_case("duplicate_question_raises", dup_question, True))
    orphan_answer = False
    try:
        build_answer_index(
            [DefenseAnswer("ZZ", "x", "b", "answered", "r", "2026-01-22", [], "")],
            {session.questions[0].question_id: session.questions[0]})
    except DefenseSchemaError:
        orphan_answer = True
    cases.append(_case("orphan_answer_raises", orphan_answer, True))
    dup_panel = False
    try:
        build_panel_index([session.panel[0], session.panel[0]])
    except PanelValidationError:
        dup_panel = True
    cases.append(_case("duplicate_panel_raises", dup_panel, True))

    bundle = build_bundle(
        session, qa_records, class_stats, class_summary, outcome, rate,
        panel_validation, date_validation, date_consistency, qa_schema,
        task_validation, timeline_validation, fingerprint,
        detect_unanswered(qa_records))
    probe_checks = [Check("self_test_check", True, "自测构造")]
    md = render_markdown(bundle, probe_checks)
    plain = render_plain_text(bundle, probe_checks)
    html_text = render_html_fragment(bundle, probe_checks)
    tasks = render_tasks_markdown(session, qa_records, task_validation)
    cases.append(_case("markdown_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:10] in md, True))
    cases.append(_case("markdown_has_origin",
                       session.data_origin in md, True))
    cases.append(_case("markdown_has_all_questions",
                       all(q.question_id in md for q in session.questions), True))
    cases.append(_case("markdown_has_verdict",
                       outcome["verdict"] in md, True))
    cases.append(_case("plain_has_all_questions",
                       all(q.question_id in plain for q in session.questions), True))
    cases.append(_case("html_has_doctype",
                       html_text.startswith("<!DOCTYPE html>"), True))
    cases.append(_case("html_escapes_special",
                       "&amp;" in html_text, True))
    cases.append(_case("qa_record_has_task_flag",
                       qa_records[1].has_task and not qa_records[0].has_task, True))
    cases.append(_case("html_has_all_questions",
                       all(q.question_id in html_text for q in session.questions), True))
    cases.append(_case("tasks_has_track_target", TRACK_TARGET in tasks, True))
    cases.append(_case("qa_csv_rows",
                       len(render_qa_csv_rows(qa_records)), 4))
    cases.append(_case("qa_jsonl_rows",
                       len(render_qa_jsonl_rows(qa_records)), 4))
    cases.append(_case("class_csv_rows",
                       len(render_class_rows(class_stats)), 4))
    cases.append(_case("task_csv_rows",
                       len(render_task_rows(session.tasks)), 1))
    cases.append(_case("panel_csv_rows",
                       len(render_panel_rows(session.panel)), 3))
    cases.append(_case("dataset_payload_has_records",
                       len(render_dataset_payload(bundle)["qa_records"]), 4))

    for label, obj in (
        ("roundtrip_panel", session.panel[0]),
        ("roundtrip_question", session.questions[0]),
        ("roundtrip_answer", session.answers[0]),
        ("roundtrip_task", session.tasks[0]),
        ("roundtrip_qa_record", qa_records[0]),
        ("roundtrip_class_stat", class_stats["statistics"]),
    ):
        cases.append(_case(label, type(obj).from_dict(obj.to_dict()).to_dict(),
                           obj.to_dict()))
    cases.append(_case("roundtrip_session",
                       DefenseSession.from_dict(session.to_dict()).to_dict(),
                       session.to_dict()))
    return cases


# ---------------------------------------------------------------------------
# 8. 步骤实现
# ---------------------------------------------------------------------------


class Step012(Step):
    """012 proposal_defense：真实的问答绑定、闭环状态机与多格式答辩记录。"""

    SPEC_NUM = 12  # 与 steps_data.py 的 num=12 对应（审计按字面量校验）
    requires_human = True
    description = ("记录开题答辩的评委质疑与答复：六字段 schema、闭环状态机、"
                   "未答复检测、分类统计、评委/日期校验与 md/json/csv/jsonl/txt/html 多格式渲染")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config = effective_config(ctx)
        self.session: DefenseSession | None = None
        self.qa_records: list[QARecord] = []
        self.class_stats: dict[str, ClassificationStat] = {}
        self.class_summary: dict[str, Any] = {}
        self.outcome: dict[str, Any] = {}
        self.rate: dict[str, Any] = {}
        self.panel_validation: dict[str, Any] = {}
        self.date_validation: dict[str, Any] = {}
        self.date_consistency: dict[str, Any] = {}
        self.qa_schema: dict[str, Any] = {}
        self.task_validation: dict[str, Any] = {}
        self.timeline_validation: dict[str, Any] = {}
        self.fingerprint: dict[str, Any] = {}
        self.unanswered: list[str] = []
        self.bundle: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []

    def _load(self) -> None:
        self.session = load_payload(self.ctx)

    def _compute(self) -> None:
        assert self.session is not None
        session = self.session
        self.qa_records = build_qa_records(session)
        self.unanswered = detect_unanswered(self.qa_records)
        self.rate = compute_response_rate(self.qa_records)
        self.class_stats, self.class_summary = compute_classification_stats(
            self.qa_records)
        self.panel_validation = validate_panel(session.panel, session.questions)
        self.date_validation = validate_defense_date(session)
        self.date_consistency = validate_date_consistency(session, self.qa_records)
        self.qa_schema = validate_qa_schema(self.qa_records)
        self.task_validation = validate_task_tracking(session.tasks,
                                                      self.qa_records)
        self.timeline_validation = validate_state_timelines(self.qa_records)
        self.fingerprint = fingerprint_session(session, self.qa_records)
        self.outcome = compute_defense_outcome(
            self.qa_records, self.panel_validation, self.date_validation,
            self.task_validation, self.rate)
        self.bundle = build_bundle(
            session, self.qa_records, self.class_stats, self.class_summary,
            self.outcome, self.rate, self.panel_validation,
            self.date_validation, self.date_consistency, self.qa_schema,
            self.task_validation, self.timeline_validation,
            self.fingerprint, self.unanswered)

    def _write(self) -> list[Path]:
        assert self.session is not None
        session = self.session
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        main_rel = self.spec.artifact_rel

        written.append(store.write_json(
            ARTIFACT_JSON, render_dataset_payload(self.bundle)))
        written.append(store.write_csv(
            ARTIFACT_QA_CSV, render_qa_csv_rows(self.qa_records),
            fieldnames=list(QA_CSV_FIELDS)))
        written.append(store.write_jsonl(
            ARTIFACT_QA_JSONL, render_qa_jsonl_rows(self.qa_records)))
        written.append(store.write_json(
            ARTIFACT_CLASS_JSON, render_classification_payload(self.bundle)))
        written.append(store.write_csv(
            ARTIFACT_CLASS_CSV, render_class_rows(self.class_stats),
            fieldnames=list(CLASS_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_TASK_CSV, render_task_rows(session.tasks),
            fieldnames=list(TASK_CSV_FIELDS)))
        written.append(store.write_csv(
            ARTIFACT_PANEL_CSV, render_panel_rows(session.panel),
            fieldnames=list(PANEL_CSV_FIELDS)))
        written.append(store.write_text(
            ARTIFACT_TASKS,
            render_tasks_markdown(session, self.qa_records,
                                  self.task_validation)))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(self.bundle, self.config,
                                        self.selftest_results)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        # 主报告里要渲染验收断言表，存在自引用：先按预览断言渲染 plain/html/main，
        # 再基于已落盘的预览报告重算断言并覆写，使各格式表内状态与最终一致。
        preview_checks = self._checks(report_text="")
        written.append(store.write_text(
            ARTIFACT_PLAIN, render_plain_text(self.bundle, preview_checks)))
        written.append(store.write_text(
            ARTIFACT_HTML, render_html_fragment(self.bundle, preview_checks)))
        preview_report = render_markdown(self.bundle, preview_checks)
        written.append(store.write_text(main_rel, preview_report))
        final_checks = self._checks(report_text=preview_report)
        final_report = render_markdown(self.bundle, final_checks)
        store.write_text(main_rel, final_report)
        store.write_text(ARTIFACT_PLAIN,
                         render_plain_text(self.bundle, final_checks))
        store.write_text(ARTIFACT_HTML,
                         render_html_fragment(self.bundle, final_checks))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._compute()
        written = self._write()
        assert self.session is not None
        return self.ctx.result(
            artifacts=written,
            metrics={
                "question_count": len(self.session.questions),
                "answer_count": len(self.session.answers),
                "panel_count": len(self.session.panel),
                "task_count": len(self.session.tasks),
                "qa_record_count": len(self.qa_records),
                "unanswered_count": self.rate["unanswered"],
                "closed_count": self.rate["closed"],
                "response_rate": self.rate["response_rate"],
                "closure_rate": self.rate["closure_rate"],
                "category_count": self.class_summary["category_count"],
                "high_severity_total": self.class_summary["high_severity_total"],
                "verdict": self.outcome["verdict"],
                "requires_followup": self.outcome["requires_followup"],
                "panel_validation_ok": self.panel_validation["ok"],
                "date_validation_ok": self.date_validation["ok"],
                "task_validation_ok": self.task_validation["ok"],
                "timeline_validation_ok": self.timeline_validation["ok"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "data_origin": self.session.data_origin,
                "requires_human": self.requires_human,
            },
            note="评委问题、答复正文、依据、答复人与时间均来自输入材料；"
                 "程序只做绑定、闭环状态机、分类统计、日期/评委校验与多格式渲染，"
                 "绝不代替任何人作答",
        )

    def _checks(self, *, report_text: str | None = None) -> list[Check]:
        """把 012 验收标准逐条转成基于产物内容/真实计算结果的复核断言。"""
        session = self.session
        checks: list[Check] = []
        if session is None:
            return [Check("dataset_loaded", False, "数据集未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(self.spec.artifact_rel)
            except (FileNotFoundError, OSError):
                report_text = ""

        checks.append(Check(
            "every_question_has_six_field_schema",
            bool(self.qa_schema.get("ok")),
            f"六字段 schema 校验问题 {self.qa_schema.get('issues')}",
            ARTIFACT_JSON))
        qids = set(session.question_ids)
        checks.append(Check(
            "every_answer_bound_to_existing_question",
            len(self.qa_records) == len(session.questions)
            and all(r.question_id in qids and r.answer.strip()
                    for r in self.qa_records),
            f"绑定 {len(self.qa_records)} 条 / 质疑 {len(session.questions)} 条",
            ARTIFACT_QA_CSV))
        checks.append(Check(
            "no_program_generated_answers",
            bool(self.qa_records)
            and all(r.responder.strip() for r in self.qa_records)
            and all(r.issue_count == 0 for r in self.qa_records),
            "每条答复均带人工答复人且无代答痕迹；程序不生成答复内容",
            ARTIFACT_QA_JSONL))
        checks.append(Check(
            "unanswered_detection_count_matches",
            len(self.unanswered) == self.rate["unanswered"]
            and self.rate["unanswered"] == 0,
            f"未答复检测 {len(self.unanswered)} 条，"
            f"率计算未答复 {self.rate['unanswered']} 条",
            ARTIFACT_VERIFICATION))
        checks.append(Check(
            "every_task_tracked_in_task_file",
            bool(self.task_validation.get("ok"))
            and self.task_validation.get("tracked_count")
            == self.task_validation.get("task_total"),
            f"待办 {self.task_validation.get('tracked_count')}"
            f"/{self.task_validation.get('task_total')} 登记到 "
            f"{self.task_validation.get('tracked_target')}",
            ARTIFACT_TASK_CSV))
        checks.append(Check(
            "closure_state_machine_consistent",
            bool(self.timeline_validation.get("ok")),
            f"状态转移校验 {self.timeline_validation.get('transitions_checked')} 步，"
            f"问题 {self.timeline_validation.get('issues')}",
            ARTIFACT_JSON))
        try:
            class_rows = io.read_csv(self.store.resolve(ARTIFACT_CLASS_CSV))
            recomputed = sum(int(row["count"]) for row in class_rows)
        except (FileNotFoundError, OSError, ValueError, KeyError):
            recomputed = -1
        checks.append(Check(
            "classification_stats_recomputable_from_csv",
            recomputed == len(self.qa_records),
            f"从分类 CSV 复算计数 {recomputed} / 记录 {len(self.qa_records)}",
            ARTIFACT_CLASS_CSV))
        checks.append(Check(
            "panel_information_valid",
            bool(self.panel_validation.get("ok")),
            f"评委 {self.panel_validation.get('member_count')} 人，"
            f"主席 {self.panel_validation.get('chair_count')}，"
            f"问题 {self.panel_validation.get('issues')}",
            ARTIFACT_PANEL_CSV))
        checks.append(Check(
            "defense_date_and_sequence_valid",
            bool(self.date_validation.get("ok"))
            and bool(self.date_consistency.get("ok")),
            f"日期窗口 {self.date_validation.get('within_range')}，"
            f"时序问题 {self.date_consistency.get('issues')}",
            ARTIFACT_VERIFICATION))
        recomputed_outcome = compute_defense_outcome(
            self.qa_records, self.panel_validation, self.date_validation,
            self.task_validation, self.rate)
        checks.append(Check(
            "defense_outcome_explicit_and_recomputable",
            self.outcome.get("verdict") in VERDICTS
            and bool(self.outcome.get("verdict_label"))
            and bool(self.outcome.get("basis"))
            and recomputed_outcome["verdict"] == self.outcome.get("verdict"),
            f"判定 {self.outcome.get('verdict')} / "
            f"{self.outcome.get('verdict_label')}，可由计数复算",
            ARTIFACT_JSON))
        checks.append(Check(
            "response_and_closure_rates_bounded",
            bool(self.rate.get("all_bounded"))
            and 0.0 <= self.rate.get("response_rate", -1) <= 1.0
            and 0.0 <= self.rate.get("closure_rate", -1) <= 1.0,
            f"答复率 {self.rate.get('response_rate')}，"
            f"闭环率 {self.rate.get('closure_rate')}",
            ARTIFACT_VERIFICATION))
        try:
            csv_rows = io.read_csv(self.store.resolve(ARTIFACT_QA_CSV))
            jsonl_rows = io.read_jsonl(self.store.resolve(ARTIFACT_QA_JSONL))
            plain = self.store.read_text(ARTIFACT_PLAIN)
            html_text = self.store.read_text(ARTIFACT_HTML)
        except (FileNotFoundError, OSError, ValueError):
            csv_rows, jsonl_rows, plain, html_text = [], [], "", ""
        multiformat_ok = (
            len(csv_rows) == len(self.qa_records)
            and len(jsonl_rows) == len(self.qa_records)
            and all(r.question_id in plain for r in self.qa_records)
            and all(r.question_id in html_text for r in self.qa_records))
        checks.append(Check(
            "multiformat_renderings_consistent",
            multiformat_ok,
            f"CSV {len(csv_rows)} / JSONL {len(jsonl_rows)} / "
            f"TXT+HTML 均含全部 {len(self.qa_records)} 条记录",
            ARTIFACT_QA_CSV))
        checks.append(Check(
            "html_document_structure_valid",
            bool(html_text) and html_text.startswith("<!DOCTYPE html>")
            and "</html>" in html_text,
            "HTML 渲染具备文档头与闭合标签", ARTIFACT_HTML))
        try:
            dataset_payload = self.store.read_json(ARTIFACT_JSON)
            rebuilt = DefenseSession.from_dict(dataset_payload["dataset"])
            roundtrip_ok = rebuilt.to_dict() == dataset_payload["dataset"]
            rebuilt_records = [QARecord.from_dict(x)
                               for x in dataset_payload["qa_records"]]
            fp2 = fingerprint_session(rebuilt, rebuilt_records)
            fp_ok = fp2["session_sha256"] == self.fingerprint["session_sha256"]
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            roundtrip_ok, fp_ok = False, False
        checks.append(Check(
            "structured_json_roundtrip",
            roundtrip_ok, "结构化 JSON 反序列化后与写入内容一致",
            ARTIFACT_JSON))
        checks.append(Check(
            "session_fingerprint_recomputable",
            fp_ok, "从 JSON 复算的逐条指纹与记录一致",
            ARTIFACT_JSON))
        try:
            tasks_text = self.store.read_text(ARTIFACT_TASKS)
        except (FileNotFoundError, OSError):
            tasks_text = ""
        checks.append(Check(
            "task_tracking_file_declares_target",
            bool(tasks_text) and TRACK_TARGET in tasks_text,
            f"待办明细声明跟踪文件 {TRACK_TARGET}", ARTIFACT_TASKS))
        checks.append(Check(
            "qa_csv_row_count_matches",
            len(csv_rows) == len(self.qa_records),
            f"问答 CSV {len(csv_rows)} 行 / 记录 {len(self.qa_records)} 条",
            ARTIFACT_QA_CSV))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and session.data_origin in report_text,
            f"报告声明数据来源 {session.data_origin}",
            self.spec.artifact_rel))
        checks.append(Check(
            "report_states_acceptance_criterion",
            bool(report_text)
            and spec_of(STEP_NUM).acceptance[:10] in report_text,
            "报告回写原始验收标准便于人工复核",
            self.spec.artifact_rel))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step012


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自检整步
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 012 proposal_defense：问答记录、闭环状态机与多格式渲染")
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

