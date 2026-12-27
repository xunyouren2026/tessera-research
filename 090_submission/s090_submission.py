# -*- coding: utf-8 -*-
"""步骤 090/100 · submission：提交投稿系统，记录稿件编号。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=90 记录，本模块不另写一套）：
    职责  : 提交投稿系统，记录稿件编号
    输入  : 089（格式合规稿与材料包）
    输出  : 投稿回执 + 稿件编号
    产物  : outputs/090_submission_receipt.pdf（合法 PDF 1.4）
    验收  : 回执存档；作者信息与贡献声明一致；提交时间记录
    关联  : 无（rk 为空，属流程管理步）

本模块把「已由研究者在投稿系统中完成提交」这一事实，转成**可复算、可归档、
可核对**的记录工作。核心计算链：

    1. **装载与结构化**（``load_input`` / ``parse_*``）：把录入的投稿记录解析为
       8 个数据模型（作者、贡献条目、材料清单、提交项、投稿记录本体、时间戳、
       稿件编号核对、齐全性核对）。缺字段、类型不符、编号重复一律抛错，
       不静默兜底造假数据。
    2. **作者—贡献一致性核对**（``match_contributions``）：按作者编号优先、
       姓名精确次之、姓名模糊（Jaro-Winkler）末之三级匹配，把贡献声明条目
       落到作者上；核对每位作者是否在贡献声明中出现、出现顺序是否与作者
       顺序一致、贡献角色是否有缺口、是否存在无人认领的贡献条目。
    3. **提交时序核对**（``check_timeline``）：解析定稿时间 / 投稿时间 /
       回执签发时间，核对「定稿 ≤ 投稿 ≤ 回执」，并复算两段时间差（秒）。
    4. **稿件编号核对**（``check_manuscript_number``）：非空、字符集、长度、
       含数字、与历史编号不重复，五项逐条给出结论。
    5. **必填提交项齐全性**（``check_completeness``）：按固定的 11 项提交清单
       逐项核对状态与证据文件是否能在材料清单中定位；缺项如实记为 pending，
       绝不伪造为通过。
    6. **回执归档**（``build_receipt_document`` / ``render_receipt_markdown``）：
       产出合法 PDF 1.4（纯标准库装配 Catalog/Pages/Page/Contents/Font，
       精确字节偏移 xref、trailer、startxref、%%EOF）、同名中文全文 .md、
       结构化 .json、清单 .csv、作者映射 .csv 与核验记录。

程序不做、也绝不伪装做的事：
    * 不替人投稿、不联网：运行环境无网络，本模块不访问任何投稿系统，
      只处理研究者已经录入的提交记录与回执字段；产物中明确声明「未联网投稿」。
    * 不伪造回执：没有真实提交记录时相关字段一律记为 pending，不编造稿件编号。
    * 不把本地一致性核对说成「已通过审稿」：本地核对只证明录入材料内部自洽。
    * 不替作者署名、不替作者分配贡献角色：核对结果只陈述差异，不修改输入。
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 声明。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 090_submission/s090_submission.py --self-test
    python 090_submission/s090_submission.py --selftest
    python -m research_agent run 090 --selftest
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（090_submission/），不是 Python 包。
# 加入项目根，使本文件独立运行时仍能导入 research_agent 框架。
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
# 0. 常量、枚举集合与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 90
SLUG = "submission"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel            # 090_submission_receipt.pdf
ARTIFACT_MD = "090_submission_receipt.md"                 # 同名中文全文
ARTIFACT_JSON = "090_submission_receipt.json"             # 结构化回执
ARTIFACT_CHECKLIST_CSV = "090_checklist.csv"              # 必填提交项核对清单
ARTIFACT_AUTHOR_CSV = "090_author_map.csv"                # 作者—贡献映射明细
ARTIFACT_PDF_LAYOUT = "090_pdf_layout.json"               # PDF 对象布局与偏移
ARTIFACT_SELFTEST = "090_self_test.json"                  # 内嵌自测记录
ARTIFACT_VERIFICATION = "090_verification.json"            # 核验记录

INPUT_NAME = "090_input"
UPSTREAM_STEP = 89

# 上游步骤目录型产物中的关键文件（用于交叉核对材料清单是否存在）。
UPSTREAM_MANUSCRIPT = "manuscript.md"
UPSTREAM_CONTRIBUTIONS = "contributions.md"

# 必填提交项：固定清单，逐项核对，缺项记 pending。
REQUIRED_SUBMISSION_ITEMS = (
    "manuscript_file",
    "figures",
    "references",
    "supplementary",
    "cover_letter",
    "author_metadata",
    "contribution_statement",
    "conflict_of_interest",
    "data_availability",
    "ethics_approval",
    "receipt_confirmed",
)

ITEM_LABELS = {
    "manuscript_file": "主稿文件（正文）",
    "figures": "图表清单",
    "references": "参考文献表",
    "supplementary": "补充材料",
    "cover_letter": "投稿信",
    "author_metadata": "作者与机构信息",
    "contribution_statement": "贡献声明",
    "conflict_of_interest": "利益冲突声明",
    "data_availability": "数据可用性声明",
    "ethics_approval": "伦理审批信息",
    "receipt_confirmed": "投稿系统回执确认",
}

ITEM_STATUS_PROVIDED = "provided"
ITEM_STATUS_PENDING = "pending"
ALLOWED_ITEM_STATUS = (ITEM_STATUS_PROVIDED, ITEM_STATUS_PENDING)

# 姓名模糊匹配的相似度下限（可被 ctx.config_value 覆盖）。
NAME_MATCH_THRESHOLD = 0.88
NAME_MATCH_THRESHOLD_KEY = "submission_name_match_threshold"

# 时间戳解析支持的形态。
TIMESTAMP_RE = re.compile(
    r"^(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})"
    r"(?:[T ](?P<hh>\d{2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?)?"
    r"\s*(?P<tz>Z|[+-]\d{2}:?\d{2})?$"
)

# 稿件编号：允许字母、数字、点、下划线、连字符与斜杠，长度 4..40。
MANUSCRIPT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{3,39}$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
CJK_RE = re.compile(r"[\u3400-\u9fff]")
ASCII_PRINTABLE_RE = re.compile(r"^[\x20-\x7e]+$")
UNICODE_TAG_RE = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")

# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）。
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 10
PDF_LEADING = 13
PDF_MARGIN_LEFT = 54
PDF_TOP_Y = 744
PDF_LINE_WIDTH = 94
PDF_LINES_PER_PAGE = 50
PDF_PRODUCER = "research_agent stdlib pdf14 (step090 submission)"

# PDF 固定对象体（全部 ASCII，便于字节级偏移复算）。
PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% step090 submission receipt; stdlib-pdf-1.4; "
               b"ascii-transliterated content; see companion .md\n")
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_FONT_BOLD_BODY = (b"<< /Type /Font /Subtype /Type1 "
                      b"/BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

# PDF 内容流里的行首标记：'# ' 为主标题，'## ' 为小节标题。
PDF_TITLE_MARKER = "# "
PDF_SECTION_MARKER = "## "

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于在 PDF 字节中直接 grep）。
OFFLINE_TAG = "OFFLINE-SUBMISSION: NO ONLINE SUBMISSION WAS PERFORMED BY THIS PROGRAM"
OFFLINE_STATEMENT = (
    "本程序未联网投稿：仅在本地归档研究者录入的提交记录与回执字段，"
    "没有访问任何投稿系统，也没有代替作者完成任何提交动作。"
)
ARCHIVE_STATEMENT = (
    "本回执由步骤 090 在本地生成，用于归档投稿记录；"
    "它证明录入材料内部自洽，不等于投稿已被期刊接收，也不代表已通过审稿。"
)

# 核对结论状态集合。
STATUS_OK = "ok"
STATUS_INVALID = "invalid"
STATUS_MISSING = "missing"
STATUS_PENDING = "pending"
STATUS_COMPLETE = "complete"

CONSISTENT_MATCH = "matched"
CONSISTENT_FUZZY = "matched_fuzzy"
CONSISTENT_ABSENT = "absent"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」「程序侧错误」「自测失败」
# ---------------------------------------------------------------------------


class SubmissionSchemaError(ValueError):
    """投稿记录的字段、类型或结构不符合 schema。"""


class AuthorConsistencyError(ValueError):
    """作者列表或贡献声明结构自相矛盾（如编号重复、条目无法解析）。"""


class TimestampParseError(ValueError):
    """时间戳无法按受支持的形态解析。"""


class CompletenessError(ValueError):
    """提交项清单结构非法（如出现未登记的必填项定义）。"""


class PDFBuildError(ValueError):
    """PDF 对象装配或内容流构造失败（程序侧问题）。"""


class PDFValidationError(ValueError):
    """PDF 字节结构与 xref 偏移不一致，产物不合格。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 通用取值助手
# ---------------------------------------------------------------------------


def _as_text(value: Any) -> str:
    """把任意标量收敛为字符串；None 与布尔有专门处理。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _as_bool(value: Any, *, default: bool = False) -> bool:
    """把常见布尔写法收敛为 bool；无法判断时返回 default。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = _as_text(value).strip().casefold()
    if text in {"true", "yes", "y", "1", "on"}:
        return True
    if text in {"false", "no", "n", "0", "off"}:
        return False
    return default


def _as_int(value: Any, default: int = 0) -> int:
    """把数值/数字串收敛为 int；失败时返回 default。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = _as_text(value).strip()
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    return default


def _as_mapping(value: Any) -> dict[str, Any]:
    """把输入收敛为 dict；非 Mapping 一律返回空 dict。"""
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    """把输入收敛为 list；非 list/tuple 一律返回空 list。"""
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _as_text_list(value: Any) -> list[str]:
    """把字符串或序列收敛为字符串列表（去空白、去空串）。"""
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, (list, tuple)):
        parts = [_as_text(item) for item in value]
    else:
        parts = []
    return [part.strip() for part in parts if part.strip()]


def _round(value: float, digits: int = 4) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(Path(path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


# ---------------------------------------------------------------------------
# 3. 文本规范化、相似度与时间戳内核
# ---------------------------------------------------------------------------


def normalize_space(value: Any) -> str:
    """把连续空白（含换行、制表）折叠为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", _as_text(value)).strip()


def fold_unicode(value: Any) -> str:
    """NFKC 兼容归一化，供标识符与文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_text(value))


def normalize_name(value: Any) -> str:
    """姓名规范化：折叠空白、去首尾标点、统一小写。"""
    text = fold_unicode(value).casefold().strip()
    text = re.sub(r"^[\s\W_]+|[\s\W_]+$", "", text)
    return normalize_space(text)


def compact_text(value: Any) -> str:
    """去掉全部非词字符（含空白与标点），用于子串包含判断。"""
    return NON_WORD_RE.sub("", fold_unicode(value).casefold())


def name_tokens(value: Any) -> list[str]:
    """把姓名切成词元（拉丁词 + 单个 CJK 字），保持原文出现顺序。

    用于交集判断，因此顺序只影响可读性，不影响 Jaccard 的数值。
    """
    text = fold_unicode(value).casefold()
    tokens: list[str] = []
    for match in re.finditer(r"[a-z0-9]+|[\u3400-\u9fff]", text):
        tokens.append(match.group(0))
    return tokens


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = set(name_tokens(left)), set(name_tokens(right))
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于姓名近似度复算。"""
    a, b = _as_text(left), _as_text(right)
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
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def normalized_similarity(left: Any, right: Any) -> float:
    """1 - 编辑距离 / 较长串长度；两者皆空时定义为 1.0。"""
    a, b = _as_text(left), _as_text(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度（匹配窗口 + 转置计数），作为模糊匹配的基准。"""
    a, b = _as_text(left), _as_text(right)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    if window < 0:
        window = 0
    a_flags = [False] * len(a)
    b_flags = [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        low = max(0, i - window)
        high = min(i + window + 1, len(b))
        for j in range(low, high):
            if b_flags[j]:
                continue
            if b[j] != ch:
                continue
            a_flags[i] = True
            b_flags[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    sequence_a = [a[i] for i in range(len(a)) if a_flags[i]]
    sequence_b = [b[j] for j in range(len(b)) if b_flags[j]]
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b) if x != y)
    transpositions //= 2
    return (
        matches / len(a)
        + matches / len(b)
        + (matches - transpositions) / matches
    ) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权，用于姓名模糊匹配。"""
    jaro = jaro_similarity(left, right)
    if jaro <= 0.0:
        return 0.0
    a, b = _as_text(left), _as_text(right)
    prefix = 0
    for x, y in zip(a, b):
        if x != y:
            break
        prefix += 1
        if prefix >= max_prefix:
            break
    return jaro + prefix * scale * (1.0 - jaro)


def sha256_text(value: Any) -> str:
    """文本的 SHA-256 十六进制摘要。"""
    return hashlib.sha256(_as_text(value).encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    """稳定序列化（排序键、无多余空白），用于指纹计算。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_obj(obj: Any) -> str:
    """对象规范化后的 SHA-256 摘要（键顺序无关）。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def parse_timestamp(value: Any) -> datetime:
    """解析 ISO 风格时间戳；带时区则保留 tzinfo，不带时区则为 naive。

    支持：``YYYY-MM-DD``、``YYYY-MM-DDTHH:MM``、``YYYY-MM-DDTHH:MM:SS``，
    可带 ``Z`` 或 ``+HH:MM`` / ``+HHMM`` 偏移，日与时之间可用 ``T`` 或空格。
    """
    raw = _as_text(value).strip()
    if not raw:
        raise TimestampParseError("时间戳为空")
    match = TIMESTAMP_RE.match(raw)
    if not match:
        raise TimestampParseError(f"无法解析的时间戳：{raw!r}")
    parts = match.groupdict()
    year = int(parts["y"])
    month = int(parts["m"])
    day = int(parts["d"])
    hour = int(parts["hh"]) if parts["hh"] is not None else 0
    minute = int(parts["mm"]) if parts["mm"] is not None else 0
    second = int(parts["ss"]) if parts["ss"] is not None else 0
    if hour > 23 or minute > 59 or second > 59:
        raise TimestampParseError(f"时间戳时分秒越界：{raw!r}")
    tzinfo: timezone | None = None
    tz_text = parts["tz"]
    if tz_text:
        if tz_text == "Z":
            tzinfo = timezone.utc
        else:
            sign = 1 if tz_text[0] == "+" else -1
            digits = tz_text[1:].replace(":", "")
            offset_hours = int(digits[:2])
            offset_minutes = int(digits[2:4]) if len(digits) >= 4 else 0
            if offset_hours > 23 or offset_minutes > 59:
                raise TimestampParseError(f"时区偏移越界：{raw!r}")
            delta = timedelta(hours=offset_hours, minutes=offset_minutes)
            tzinfo = timezone(sign * delta)
    try:
        return datetime(year, month, day, hour, minute, second, tzinfo=tzinfo)
    except ValueError as exc:
        raise TimestampParseError(f"非法时间戳 {raw!r}: {exc}") from exc


def to_utc(moment: datetime) -> datetime:
    """把时间戳统一折算到 UTC；naive 视为 UTC（调用方需另行记录该事实）。"""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def format_duration(seconds: Any) -> str:
    """把秒数渲染成「N 天 H 小时 M 分 S 秒」。"""
    total = max(0, _as_int(seconds, 0))
    days, rest = divmod(total, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    if days:
        parts.append(f"{days} 天")
    if hours or days:
        parts.append(f"{hours} 小时")
    if minutes or hours or days:
        parts.append(f"{minutes} 分")
    parts.append(f"{secs} 秒")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class AuthorRecord:
    """一位署名作者。order 为署名顺序，从 1 开始。"""

    author_id: str = ""
    name: str = ""
    email: str = ""
    affiliation: str = ""
    order: int = 0
    corresponding: bool = False
    roles: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "author_id": self.author_id,
            "name": self.name,
            "email": self.email,
            "affiliation": self.affiliation,
            "order": self.order,
            "corresponding": self.corresponding,
            "roles": list(self.roles),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuthorRecord":
        data = _as_mapping(payload)
        return cls(
            author_id=_as_text(data.get("author_id")).strip(),
            name=normalize_space(data.get("name")),
            email=_as_text(data.get("email")).strip(),
            affiliation=normalize_space(data.get("affiliation")),
            order=_as_int(data.get("order"), 0),
            corresponding=_as_bool(data.get("corresponding"), default=False),
            roles=_as_text_list(data.get("roles")),
        )

    def normalized_name(self) -> str:
        """规范化后的姓名，用于一致性匹配。"""
        return normalize_name(self.name)

    def email_present(self) -> bool:
        """邮箱是否既存在又符合基本格式。"""
        return bool(EMAIL_RE.match(self.email or ""))


@dataclass
class ContributionEntry:
    """贡献声明中的一条（作者 + 角色 + 文本）。"""

    entry_index: int = 0
    author_id: str = ""
    author_name: str = ""
    roles: list[str] = field(default_factory=list)
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_index": self.entry_index,
            "author_id": self.author_id,
            "author_name": self.author_name,
            "roles": list(self.roles),
            "text": self.text,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContributionEntry":
        data = _as_mapping(payload)
        return cls(
            entry_index=_as_int(data.get("entry_index"), 0),
            author_id=_as_text(data.get("author_id")).strip(),
            author_name=normalize_space(data.get("author_name")),
            roles=_as_text_list(data.get("roles")),
            text=normalize_space(data.get("text")),
        )

    def normalized_name(self) -> str:
        """规范化后的作者名。"""
        return normalize_name(self.author_name)


@dataclass
class MaterialItem:
    """随稿提交的一份材料。sha256 为登记值，present 为提交者确认状态。"""

    name: str = ""
    sha256: str = ""
    present: bool = False
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "sha256": self.sha256,
            "present": self.present,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MaterialItem":
        data = _as_mapping(payload)
        return cls(
            name=normalize_space(data.get("name")),
            sha256=_as_text(data.get("sha256")).strip().lower(),
            present=_as_bool(data.get("present"), default=False),
            note=normalize_space(data.get("note")),
        )

    def hash_format_ok(self) -> bool:
        """登记的 SHA-256 是否为 64 位十六进制。"""
        return bool(SHA256_HEX_RE.match(self.sha256 or ""))


@dataclass
class SubmissionItem:
    """一项必填提交内容的状态。"""

    item_id: str = ""
    status: str = ITEM_STATUS_PENDING
    detail: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "status": self.status,
            "detail": self.detail,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SubmissionItem":
        data = _as_mapping(payload)
        status = _as_text(data.get("status")).strip().casefold()
        if status not in ALLOWED_ITEM_STATUS:
            status = ITEM_STATUS_PENDING
        return cls(
            item_id=_as_text(data.get("item_id")).strip(),
            status=status,
            detail=normalize_space(data.get("detail")),
            evidence=_as_text(data.get("evidence")).strip(),
        )

    def is_provided(self) -> bool:
        """该项是否登记为已提供。"""
        return self.status == ITEM_STATUS_PROVIDED


@dataclass
class ConsistencyRow:
    """一位作者在一致性核对中的逐条结论。"""

    author_id: str = ""
    author_name: str = ""
    author_order: int = 0
    status: str = CONSISTENT_ABSENT
    matched_entry_index: int = -1
    matched_author_name: str = ""
    similarity: float = 0.0
    roles_declared: list[str] = field(default_factory=list)
    roles_in_statement: list[str] = field(default_factory=list)
    roles_missing: list[str] = field(default_factory=list)
    name_in_statement_text: bool = False
    email_present: bool = False
    corresponding: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "author_id": self.author_id,
            "author_name": self.author_name,
            "author_order": self.author_order,
            "status": self.status,
            "matched_entry_index": self.matched_entry_index,
            "matched_author_name": self.matched_author_name,
            "similarity": _round(self.similarity),
            "roles_declared": list(self.roles_declared),
            "roles_in_statement": list(self.roles_in_statement),
            "roles_missing": list(self.roles_missing),
            "name_in_statement_text": self.name_in_statement_text,
            "email_present": self.email_present,
            "corresponding": self.corresponding,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConsistencyRow":
        data = _as_mapping(payload)
        return cls(
            author_id=_as_text(data.get("author_id")),
            author_name=_as_text(data.get("author_name")),
            author_order=_as_int(data.get("author_order"), 0),
            status=_as_text(data.get("status")) or CONSISTENT_ABSENT,
            matched_entry_index=_as_int(data.get("matched_entry_index"), -1),
            matched_author_name=_as_text(data.get("matched_author_name")),
            similarity=float(data.get("similarity", 0.0) or 0.0),
            roles_declared=_as_text_list(data.get("roles_declared")),
            roles_in_statement=_as_text_list(data.get("roles_in_statement")),
            roles_missing=_as_text_list(data.get("roles_missing")),
            name_in_statement_text=_as_bool(
                data.get("name_in_statement_text"), default=False),
            email_present=_as_bool(data.get("email_present"), default=False),
            corresponding=_as_bool(data.get("corresponding"), default=False),
        )


@dataclass
class ConsistencyReport:
    """作者—贡献一致性核对的整体结论。"""

    rows: list[ConsistencyRow] = field(default_factory=list)
    missing_author_ids: list[str] = field(default_factory=list)
    orphan_entry_indexes: list[int] = field(default_factory=list)
    order_observed: list[str] = field(default_factory=list)
    order_consistent: bool = False
    authors_absent_from_text: list[str] = field(default_factory=list)
    fuzzy_matches: list[str] = field(default_factory=list)
    role_gap_author_ids: list[str] = field(default_factory=list)
    consistent: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": [row.to_dict() for row in self.rows],
            "missing_author_ids": list(self.missing_author_ids),
            "orphan_entry_indexes": list(self.orphan_entry_indexes),
            "order_observed": list(self.order_observed),
            "order_consistent": self.order_consistent,
            "authors_absent_from_text": list(self.authors_absent_from_text),
            "fuzzy_matches": list(self.fuzzy_matches),
            "role_gap_author_ids": list(self.role_gap_author_ids),
            "consistent": self.consistent,
            "author_total": len(self.rows),
            "matched_total": sum(
                1 for row in self.rows
                if row.status in (CONSISTENT_MATCH, CONSISTENT_FUZZY)),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ConsistencyReport":
        data = _as_mapping(payload)
        return cls(
            rows=[ConsistencyRow.from_dict(item)
                  for item in _as_sequence(data.get("rows"))],
            missing_author_ids=_as_text_list(data.get("missing_author_ids")),
            orphan_entry_indexes=[_as_int(item, 0) for item
                                  in _as_sequence(data.get("orphan_entry_indexes"))],
            order_observed=_as_text_list(data.get("order_observed")),
            order_consistent=_as_bool(data.get("order_consistent"), default=False),
            authors_absent_from_text=_as_text_list(
                data.get("authors_absent_from_text")),
            fuzzy_matches=_as_text_list(data.get("fuzzy_matches")),
            role_gap_author_ids=_as_text_list(data.get("role_gap_author_ids")),
            consistent=_as_bool(data.get("consistent"), default=False),
        )


@dataclass
class TimelineCheck:
    """提交时序核对结论。"""

    finalized_at: str = ""
    submitted_at: str = ""
    receipt_issued_at: str = ""
    submitted_after_finalized: bool = False
    receipt_after_submitted: bool = False
    gap_seconds: int = 0
    issues: list[str] = field(default_factory=list)
    status: str = STATUS_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "finalized_at": self.finalized_at,
            "submitted_at": self.submitted_at,
            "receipt_issued_at": self.receipt_issued_at,
            "submitted_after_finalized": self.submitted_after_finalized,
            "receipt_after_submitted": self.receipt_after_submitted,
            "gap_seconds": self.gap_seconds,
            "gap_human": format_duration(self.gap_seconds),
            "issues": list(self.issues),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TimelineCheck":
        data = _as_mapping(payload)
        return cls(
            finalized_at=_as_text(data.get("finalized_at")),
            submitted_at=_as_text(data.get("submitted_at")),
            receipt_issued_at=_as_text(data.get("receipt_issued_at")),
            submitted_after_finalized=_as_bool(
                data.get("submitted_after_finalized"), default=False),
            receipt_after_submitted=_as_bool(
                data.get("receipt_after_submitted"), default=False),
            gap_seconds=_as_int(data.get("gap_seconds"), 0),
            issues=_as_text_list(data.get("issues")),
            status=_as_text(data.get("status")) or STATUS_PENDING,
        )


@dataclass
class NumberCheck:
    """稿件编号核对结论。"""

    value: str = ""
    present: bool = False
    charset_ok: bool = False
    length_ok: bool = False
    has_digit: bool = False
    unique_ok: bool = False
    duplicate_of: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    status: str = STATUS_MISSING

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "present": self.present,
            "charset_ok": self.charset_ok,
            "length_ok": self.length_ok,
            "has_digit": self.has_digit,
            "unique_ok": self.unique_ok,
            "duplicate_of": list(self.duplicate_of),
            "issues": list(self.issues),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "NumberCheck":
        data = _as_mapping(payload)
        return cls(
            value=_as_text(data.get("value")),
            present=_as_bool(data.get("present"), default=False),
            charset_ok=_as_bool(data.get("charset_ok"), default=False),
            length_ok=_as_bool(data.get("length_ok"), default=False),
            has_digit=_as_bool(data.get("has_digit"), default=False),
            unique_ok=_as_bool(data.get("unique_ok"), default=False),
            duplicate_of=_as_text_list(data.get("duplicate_of")),
            issues=_as_text_list(data.get("issues")),
            status=_as_text(data.get("status")) or STATUS_MISSING,
        )


@dataclass
class CompletenessReport:
    """必填提交项齐全性核对结论。"""

    required_ids: list[str] = field(default_factory=list)
    provided_ids: list[str] = field(default_factory=list)
    pending_ids: list[str] = field(default_factory=list)
    extra_ids: list[str] = field(default_factory=list)
    evidence_unresolved: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: str = STATUS_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "required_ids": list(self.required_ids),
            "provided_ids": list(self.provided_ids),
            "pending_ids": list(self.pending_ids),
            "extra_ids": list(self.extra_ids),
            "evidence_unresolved": list(self.evidence_unresolved),
            "notes": list(self.notes),
            "status": self.status,
            "required_total": len(self.required_ids),
            "provided_total": len(self.provided_ids),
            "pending_total": len(self.pending_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CompletenessReport":
        data = _as_mapping(payload)
        return cls(
            required_ids=_as_text_list(data.get("required_ids")),
            provided_ids=_as_text_list(data.get("provided_ids")),
            pending_ids=_as_text_list(data.get("pending_ids")),
            extra_ids=_as_text_list(data.get("extra_ids")),
            evidence_unresolved=_as_text_list(data.get("evidence_unresolved")),
            notes=_as_text_list(data.get("notes")),
            status=_as_text(data.get("status")) or STATUS_PENDING,
        )


@dataclass
class SubmissionRecord:
    """投稿记录本体（研究者录入的事实）。"""

    venue: str = ""
    venue_system: str = ""
    manuscript_title: str = ""
    manuscript_number: str = ""
    submitted_at: str = ""
    finalized_at: str = ""
    receipt_issued_at: str = ""
    submitter: str = ""
    correspondence_email: str = ""
    status: str = ""
    receipt_id: str = ""
    notes: str = ""
    human_confirmed_by: str = ""
    human_confirmed_at: str = ""
    human_note: str = ""
    prior_numbers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": self.venue,
            "venue_system": self.venue_system,
            "manuscript_title": self.manuscript_title,
            "manuscript_number": self.manuscript_number,
            "submitted_at": self.submitted_at,
            "finalized_at": self.finalized_at,
            "receipt_issued_at": self.receipt_issued_at,
            "submitter": self.submitter,
            "correspondence_email": self.correspondence_email,
            "status": self.status,
            "receipt_id": self.receipt_id,
            "notes": self.notes,
            "human_confirmed_by": self.human_confirmed_by,
            "human_confirmed_at": self.human_confirmed_at,
            "human_note": self.human_note,
            "prior_numbers": list(self.prior_numbers),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SubmissionRecord":
        data = _as_mapping(payload)
        return cls(
            venue=normalize_space(data.get("venue")),
            venue_system=normalize_space(data.get("venue_system")),
            manuscript_title=normalize_space(data.get("manuscript_title")),
            manuscript_number=_as_text(data.get("manuscript_number")).strip(),
            submitted_at=_as_text(data.get("submitted_at")).strip(),
            finalized_at=_as_text(data.get("finalized_at")).strip(),
            receipt_issued_at=_as_text(data.get("receipt_issued_at")).strip(),
            submitter=normalize_space(data.get("submitter")),
            correspondence_email=_as_text(data.get("correspondence_email")).strip(),
            status=_as_text(data.get("status")).strip(),
            receipt_id=_as_text(data.get("receipt_id")).strip(),
            notes=normalize_space(data.get("notes")),
            human_confirmed_by=normalize_space(data.get("human_confirmed_by")),
            human_confirmed_at=_as_text(data.get("human_confirmed_at")).strip(),
            human_note=normalize_space(data.get("human_note")),
            prior_numbers=_as_text_list(data.get("prior_numbers")),
        )

    def human_gate_state(self) -> str:
        """人工闸门状态：已确认 / 待确认。"""
        if self.human_confirmed_by and self.human_confirmed_at:
            return "confirmed"
        return "awaiting_confirmation"


@dataclass
class ReceiptBundle:
    """一次回执归档的全部结构化结论。"""

    record: SubmissionRecord = field(default_factory=SubmissionRecord)
    authors: list[AuthorRecord] = field(default_factory=list)
    contributions: list[ContributionEntry] = field(default_factory=list)
    contribution_text: str = ""
    materials: list[MaterialItem] = field(default_factory=list)
    items: list[SubmissionItem] = field(default_factory=list)
    consistency: ConsistencyReport = field(default_factory=ConsistencyReport)
    timeline: TimelineCheck = field(default_factory=TimelineCheck)
    number: NumberCheck = field(default_factory=NumberCheck)
    completeness: CompletenessReport = field(default_factory=CompletenessReport)
    upstream: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = DATA_ORIGIN_REAL
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "record": self.record.to_dict(),
            "authors": [item.to_dict() for item in self.authors],
            "contributions": [item.to_dict() for item in self.contributions],
            "contribution_text": self.contribution_text,
            "materials": [item.to_dict() for item in self.materials],
            "items": [item.to_dict() for item in self.items],
            "consistency": self.consistency.to_dict(),
            "timeline": self.timeline.to_dict(),
            "manuscript_number_check": self.number.to_dict(),
            "completeness": self.completeness.to_dict(),
            "upstream": dict(self.upstream),
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReceiptBundle":
        data = _as_mapping(payload)
        return cls(
            record=SubmissionRecord.from_dict(data.get("record")),
            authors=[AuthorRecord.from_dict(item)
                     for item in _as_sequence(data.get("authors"))],
            contributions=[ContributionEntry.from_dict(item)
                           for item in _as_sequence(data.get("contributions"))],
            contribution_text=_as_text(data.get("contribution_text")),
            materials=[MaterialItem.from_dict(item)
                       for item in _as_sequence(data.get("materials"))],
            items=[SubmissionItem.from_dict(item)
                   for item in _as_sequence(data.get("items"))],
            consistency=ConsistencyReport.from_dict(data.get("consistency")),
            timeline=TimelineCheck.from_dict(data.get("timeline")),
            number=NumberCheck.from_dict(
                data.get("manuscript_number_check")),
            completeness=CompletenessReport.from_dict(data.get("completeness")),
            upstream=_as_mapping(data.get("upstream")),
            generated_at=_as_text(data.get("generated_at")),
            mode=_as_text(data.get("mode")) or "real",
            data_origin=_as_text(data.get("data_origin")) or DATA_ORIGIN_REAL,
            fingerprint=_as_text(data.get("fingerprint")),
        )

    def overall_state(self) -> str:
        """回执整体状态：complete / pending / invalid。

        complete：作者—贡献一致、时序合法、编号合规且唯一、必填项齐全；
        invalid：存在硬性冲突（作者缺项、时序倒置、编号重复或格式非法）；
        pending：证据不足（缺提交时间、缺编号、必填项未齐）。
        """
        if not self.consistency.consistent:
            return STATUS_INVALID
        if self.timeline.status == STATUS_INVALID:
            return STATUS_INVALID
        if self.number.status == STATUS_INVALID:
            return STATUS_INVALID
        if self.timeline.status != STATUS_OK:
            return STATUS_PENDING
        if self.number.status != STATUS_OK:
            return STATUS_PENDING
        if self.completeness.status != STATUS_COMPLETE:
            return STATUS_PENDING
        return STATUS_COMPLETE


@dataclass
class PDFDocument:
    """一次 PDF 装配的结果；payload 为真实字节，其余为可复算的布局信息。"""

    payload: bytes = b""
    object_offsets: dict[int, int] = field(default_factory=dict)
    xref_offset: int = 0
    object_count: int = 0
    size: int = 0
    root_id: int = 1
    info_id: int = 5
    page_count: int = 0
    title: str = ""
    author: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "payload_b64": base64.b64encode(self.payload).decode("ascii"),
            "object_offsets": {str(key): int(value) for key, value
                               in sorted(self.object_offsets.items())},
            "xref_offset": self.xref_offset,
            "object_count": self.object_count,
            "size": self.size,
            "root_id": self.root_id,
            "info_id": self.info_id,
            "page_count": self.page_count,
            "title": self.title,
            "author": self.author,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PDFDocument":
        data = _as_mapping(payload)
        offsets = {int(key): int(value) for key, value
                   in _as_mapping(data.get("object_offsets")).items()}
        return cls(
            payload=base64.b64decode(
                _as_text(data.get("payload_b64")).encode("ascii")),
            object_offsets=offsets,
            xref_offset=_as_int(data.get("xref_offset"), 0),
            object_count=_as_int(data.get("object_count"), 0),
            size=_as_int(data.get("size"), 0),
            root_id=_as_int(data.get("root_id"), 1),
            info_id=_as_int(data.get("info_id"), 5),
            page_count=_as_int(data.get("page_count"), 0),
            title=_as_text(data.get("title")),
            author=_as_text(data.get("author")),
        )

    @property
    def byte_length(self) -> int:
        """PDF 字节长度。"""
        return len(self.payload)


# ---------------------------------------------------------------------------
# 5. 输入解析：把录入材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_authors(raw: Any) -> list[AuthorRecord]:
    """解析作者列表；编号重复、姓名重复、顺序非法一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise AuthorConsistencyError("作者列表为空，无法核对作者信息")
    authors: list[AuthorRecord] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise AuthorConsistencyError(
                f"第 {index + 1} 位作者不是对象（收到 {type(item).__name__}）")
        author = AuthorRecord.from_dict(item)
        if not author.name:
            raise AuthorConsistencyError(f"第 {index + 1} 位作者缺少 name 字段")
        if author.author_id and author.author_id in seen_ids:
            raise AuthorConsistencyError(
                f"作者编号重复：{author.author_id}")
        if author.author_id:
            seen_ids.add(author.author_id)
        normalized = author.normalized_name()
        if normalized in seen_names:
            raise AuthorConsistencyError(f"作者姓名重复：{author.name}")
        seen_names.add(normalized)
        authors.append(author)
    orders = sorted(author.order for author in authors)
    if orders != list(range(1, len(authors) + 1)):
        raise AuthorConsistencyError(
            f"作者署名顺序必须是从 1 开始的连续整数，实际为 {orders}")
    return authors


def parse_contributions(raw: Any) -> tuple[str, list[ContributionEntry]]:
    """解析贡献声明（正文 + 条目）。条目缺少作者名时抛错。"""
    if isinstance(raw, Mapping):
        text = normalize_space(raw.get("text"))
        raw_entries = _as_sequence(raw.get("entries"))
    else:
        text = ""
        raw_entries = _as_sequence(raw)
    entries: list[ContributionEntry] = []
    for index, item in enumerate(raw_entries):
        if not isinstance(item, Mapping):
            raise AuthorConsistencyError(
                f"第 {index + 1} 条贡献声明不是对象（收到 {type(item).__name__}）")
        entry = ContributionEntry.from_dict(item)
        entry.entry_index = index
        if not entry.author_name:
            raise AuthorConsistencyError(
                f"第 {index + 1} 条贡献声明缺少 author_name")
        if not entry.roles:
            entry.roles = _extract_roles(entry.text)
        entries.append(entry)
    if not text and entries:
        text = " ".join(entry.text for entry in entries if entry.text)
    return text, entries


def _extract_roles(text: Any) -> list[str]:
    """从贡献文本冒号之后的部分推断角色词表（仅作辅助，缺项如实标记）。"""
    body = normalize_space(text)
    if ":" in body:
        body = body.split(":", 1)[1]
    elif "：" in body:
        body = body.split("：", 1)[1]
    parts = [part.strip() for part in re.split(r"[,;、，；]", body)]
    return [part for part in parts if part]


def parse_materials(raw: Any) -> list[MaterialItem]:
    """解析材料清单；同名材料重复时抛错。"""
    items = _as_sequence(raw)
    materials: list[MaterialItem] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise SubmissionSchemaError(
                f"第 {index + 1} 项材料不是对象（收到 {type(item).__name__}）")
        material = MaterialItem.from_dict(item)
        if not material.name:
            raise SubmissionSchemaError(f"第 {index + 1} 项材料缺少 name 字段")
        if material.name in seen:
            raise SubmissionSchemaError(f"材料清单存在重复条目：{material.name}")
        seen.add(material.name)
        materials.append(material)
    return materials


def parse_items(raw: Any) -> list[SubmissionItem]:
    """解析提交项状态表；重复的 item_id 抛错。"""
    items = _as_sequence(raw)
    parsed: list[SubmissionItem] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise SubmissionSchemaError(
                f"第 {index + 1} 项提交内容不是对象（收到 {type(item).__name__}）")
        entry = SubmissionItem.from_dict(item)
        if not entry.item_id:
            raise SubmissionSchemaError(f"第 {index + 1} 项提交内容缺少 item_id")
        if entry.item_id in seen:
            raise SubmissionSchemaError(
                f"提交内容存在重复编号：{entry.item_id}")
        seen.add(entry.item_id)
        parsed.append(entry)
    return parsed


def parse_submission_record(payload: Mapping[str, Any]) -> SubmissionRecord:
    """解析投稿记录本体。"""
    data = _as_mapping(payload)
    record = SubmissionRecord.from_dict(data)
    if not record.manuscript_title:
        raise SubmissionSchemaError("投稿记录缺少 manuscript_title")
    if not record.venue:
        raise SubmissionSchemaError("投稿记录缺少 venue")
    return record


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型，缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise SubmissionSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    authors = parse_authors(data.get("authors"))
    contribution_text, contributions = parse_contributions(
        data.get("contribution_statement"))
    materials = parse_materials(data.get("materials"))
    items = parse_items(data.get("submission_items"))
    record = parse_submission_record(data.get("submission"))
    record.prior_numbers = _as_text_list(data.get("prior_manuscript_numbers"))
    human = _as_mapping(data.get("human_confirmation"))
    record.human_confirmed_by = normalize_space(human.get("confirmed_by"))
    record.human_confirmed_at = _as_text(human.get("confirmed_at")).strip()
    record.human_note = normalize_space(human.get("note"))
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "record": record,
        "authors": authors,
        "contribution_text": contribution_text,
        "contributions": contributions,
        "materials": materials,
        "items": items,
        "upstream_note": normalize_space(data.get("upstream_note")),
    }


# ---------------------------------------------------------------------------
# 6. 核心算法一：作者—贡献一致性核对
# ---------------------------------------------------------------------------


def _role_key(value: Any) -> str:
    """角色名的比较键：折叠空白、小写、去首尾标点。"""
    return normalize_name(value)


def _roles_missing(declared: Sequence[str], actual: Sequence[str]) -> list[str]:
    """返回声明中有、贡献声明里没有的角色（按声明顺序）。"""
    actual_keys = {_role_key(item) for item in actual}
    missing = [item for item in declared if _role_key(item) not in actual_keys]
    return missing


def _best_fuzzy_candidate(
    name: str,
    candidates: Sequence[ContributionEntry],
    *,
    threshold: float,
) -> tuple[int, float]:
    """在候选条目中找与给定姓名最相似的一条；返回 (条目下标, 相似度)。"""
    best_index = -1
    best_score = 0.0
    for candidate in candidates:
        score = jaro_winkler(compact_text(name),
                             compact_text(candidate.author_name))
        if score > best_score:
            best_score = score
            best_index = candidate.entry_index
    if best_score < threshold:
        return -1, best_score
    return best_index, best_score


def match_contributions(
    authors: Sequence[AuthorRecord],
    contributions: Sequence[ContributionEntry],
    *,
    statement_text: str = "",
    threshold: float = NAME_MATCH_THRESHOLD,
) -> ConsistencyReport:
    """把贡献声明条目落到作者上，并给出一致性结论。

    匹配优先级：作者编号精确 → 姓名精确 → 姓名模糊（Jaro-Winkler ≥ 阈值）。
    一致性要求：每位作者都有对应条目、条目都被作者认领、贡献声明中出现的
    作者顺序与署名顺序一致、每位作者都出现在贡献声明正文里、声明的角色
    没有缺口。任一条不满足即判为不一致，并逐条记录差异。
    """
    if threshold < 0.0 or threshold > 1.0:
        raise AuthorConsistencyError(f"姓名匹配阈值必须落在 [0,1]，收到 {threshold}")
    authors = list(authors)
    contributions = list(contributions)
    compact_statement = compact_text(statement_text)
    used_entries: set[int] = set()
    rows: list[ConsistencyRow] = []
    missing_author_ids: list[str] = []
    fuzzy_matches: list[str] = []
    role_gap_author_ids: list[str] = []
    authors_absent_from_text: list[str] = []

    for author in authors:
        row = ConsistencyRow(
            author_id=author.author_id,
            author_name=author.name,
            author_order=author.order,
            roles_declared=list(author.roles),
            email_present=author.email_present(),
            corresponding=author.corresponding,
        )
        row.name_in_statement_text = bool(
            author.normalized_name() and
            compact_text(author.name) in compact_statement)
        if not row.name_in_statement_text:
            authors_absent_from_text.append(author.author_id or author.name)

        candidates = [entry for entry in contributions
                      if entry.entry_index not in used_entries]
        matched: ContributionEntry | None = None
        if author.author_id:
            for entry in candidates:
                if entry.author_id and entry.author_id == author.author_id:
                    matched = entry
                    break
        if matched is None:
            normalized = author.normalized_name()
            for entry in candidates:
                if entry.normalized_name() == normalized:
                    matched = entry
                    break
        if matched is None and candidates:
            index, score = _best_fuzzy_candidate(
                author.name, candidates, threshold=threshold)
            if index >= 0:
                for entry in candidates:
                    if entry.entry_index == index:
                        matched = entry
                        row.similarity = _round(score)
                        row.status = CONSISTENT_FUZZY
                        fuzzy_matches.append(author.author_id or author.name)
                        break
        if matched is None:
            row.status = CONSISTENT_ABSENT
            missing_author_ids.append(author.author_id or author.name)
            rows.append(row)
            continue
        if row.status != CONSISTENT_FUZZY:
            row.status = CONSISTENT_MATCH
            row.similarity = 1.0
        used_entries.add(matched.entry_index)
        row.matched_entry_index = matched.entry_index
        row.matched_author_name = matched.author_name
        row.roles_in_statement = list(matched.roles)
        row.roles_missing = _roles_missing(author.roles, matched.roles)
        if row.roles_missing:
            role_gap_author_ids.append(author.author_id or author.name)
        rows.append(row)

    orphan_entry_indexes = [entry.entry_index for entry in contributions
                            if entry.entry_index not in used_entries]

    order_observed: list[str] = []
    for entry in contributions:
        if entry.entry_index not in used_entries:
            continue
        for row in rows:
            if row.matched_entry_index == entry.entry_index:
                label = row.author_id or row.author_name
                if label not in order_observed:
                    order_observed.append(label)
                break
    order_by_label = {row.author_id or row.author_name: row.author_order
                      for row in rows}
    observed_orders = [order_by_label.get(label, 0)
                       for label in order_observed]
    order_consistent = (
        len(order_observed) == len(authors)
        and observed_orders == list(range(1, len(authors) + 1))
    )

    consistent = (
        not missing_author_ids
        and not orphan_entry_indexes
        and order_consistent
        and not authors_absent_from_text
        and not role_gap_author_ids
    )
    return ConsistencyReport(
        rows=rows,
        missing_author_ids=missing_author_ids,
        orphan_entry_indexes=orphan_entry_indexes,
        order_observed=order_observed,
        order_consistent=order_consistent,
        authors_absent_from_text=authors_absent_from_text,
        fuzzy_matches=fuzzy_matches,
        role_gap_author_ids=role_gap_author_ids,
        consistent=consistent,
    )


# ---------------------------------------------------------------------------
# 7. 核心算法二：提交时序核对
# ---------------------------------------------------------------------------


def check_timeline(record: SubmissionRecord) -> TimelineCheck:
    """核对「定稿 ≤ 投稿 ≤ 回执」的时间顺序，并复算两段时间差。

    区分两类问题：**证据缺失**（某个时间没登记）与**时序冲突**（登记了但
    顺序矛盾）。前者记为 pending，后者记为 invalid。空值不会被当成解析
    失败，避免把「尚未登记」误报成「记录错误」。
    """
    check = TimelineCheck(
        finalized_at=record.finalized_at,
        submitted_at=record.submitted_at,
        receipt_issued_at=record.receipt_issued_at,
    )
    issues = check.issues

    finalized: datetime | None = None
    submitted: datetime | None = None
    issued: datetime | None = None

    if not record.finalized_at:
        issues.append("缺少材料定稿时间，无法比对提交时序")
    else:
        try:
            finalized = parse_timestamp(record.finalized_at)
        except TimestampParseError as exc:
            issues.append(f"定稿时间无法解析：{exc}")
    if not record.submitted_at:
        issues.append("缺少投稿时间记录")
    else:
        try:
            submitted = parse_timestamp(record.submitted_at)
        except TimestampParseError as exc:
            issues.append(f"投稿时间无法解析：{exc}")
    if not record.receipt_issued_at:
        issues.append("缺少回执签发时间")
    else:
        try:
            issued = parse_timestamp(record.receipt_issued_at)
        except TimestampParseError as exc:
            issues.append(f"回执签发时间无法解析：{exc}")

    if submitted is not None and finalized is not None:
        if finalized.tzinfo is None or submitted.tzinfo is None:
            issues.append("定稿时间或投稿时间缺少时区信息，比较结果按 UTC 解释")
        if to_utc(submitted) < to_utc(finalized):
            issues.append("投稿时间早于材料定稿时间，时序不合法")
        else:
            check.submitted_after_finalized = True
            check.gap_seconds = int(
                (to_utc(submitted) - to_utc(finalized)).total_seconds())
    if submitted is not None and issued is not None:
        if to_utc(issued) < to_utc(submitted):
            issues.append("回执签发时间早于投稿时间，时序不合法")
        else:
            check.receipt_after_submitted = True

    hard_error = any("不合法" in item or "无法解析" in item for item in issues)
    if hard_error:
        check.status = STATUS_INVALID
    elif issues:
        check.status = STATUS_PENDING
    else:
        check.status = STATUS_OK
    return check


# ---------------------------------------------------------------------------
# 8. 核心算法三：稿件编号核对
# ---------------------------------------------------------------------------


def check_manuscript_number(value: Any,
                            prior_numbers: Sequence[str] = ()) -> NumberCheck:
    """核对稿件编号：非空、字符集、长度、含数字、与历史编号不重复。"""
    raw = _as_text(value).strip()
    check = NumberCheck(value=raw)
    issues = check.issues
    if not raw:
        issues.append("稿件编号为空：投稿系统尚未返回编号或研究者尚未录入")
        check.status = STATUS_MISSING
        return check
    check.present = True
    check.charset_ok = bool(MANUSCRIPT_NUMBER_RE.match(raw))
    if not check.charset_ok:
        issues.append("稿件编号含不允许的字符（只允许字母、数字、点、下划线、连字符、斜杠）")
    check.length_ok = 4 <= len(raw) <= 40
    if not check.length_ok:
        issues.append(f"稿件编号长度 {len(raw)} 不在 4..40 区间")
    check.has_digit = any(ch.isdigit() for ch in raw)
    if not check.has_digit:
        issues.append("稿件编号不含数字")
    prior_keys = {_as_text(item).strip().casefold() for item in prior_numbers
                  if _as_text(item).strip()}
    duplicates = sorted(item for item in prior_numbers
                        if _as_text(item).strip().casefold() == raw.casefold())
    check.duplicate_of = duplicates
    check.unique_ok = not duplicates
    if duplicates:
        issues.append(f"稿件编号与历史编号重复：{', '.join(duplicates)}")
    if prior_keys and raw.casefold() in prior_keys and not duplicates:
        check.unique_ok = True
    check.status = STATUS_OK if not issues else STATUS_INVALID
    return check


# ---------------------------------------------------------------------------
# 9. 核心算法四：必填提交项齐全性
# ---------------------------------------------------------------------------


def _resolve_evidence(evidence: str,
                      materials: Sequence[MaterialItem]) -> bool:
    """证据文件名能否在材料清单中定位（精确匹配或路径后缀匹配）。"""
    if not evidence:
        return True
    target = evidence.replace("\\", "/").strip()
    for material in materials:
        name = material.name.replace("\\", "/")
        if name == target:
            return True
        if name.endswith("/" + target) or target.endswith("/" + name):
            return True
    return False


def check_completeness(items: Sequence[SubmissionItem],
                       materials: Sequence[MaterialItem],
                       *,
                       required: Sequence[str] = REQUIRED_SUBMISSION_ITEMS,
                       ) -> CompletenessReport:
    """逐项核对必填提交内容；缺项记 pending，证据无法定位也记 pending。"""
    report = CompletenessReport(required_ids=list(required))
    by_id = {item.item_id: item for item in items}
    notes = report.notes
    for item_id in required:
        item = by_id.get(item_id)
        if item is None:
            report.pending_ids.append(item_id)
            notes.append(f"必填项 {item_id} 未在录入材料中登记")
            continue
        if not item.is_provided():
            report.pending_ids.append(item_id)
            notes.append(f"必填项 {item_id} 状态为 {item.status}，尚待补齐")
            continue
        if not _resolve_evidence(item.evidence, materials):
            report.pending_ids.append(item_id)
            report.evidence_unresolved.append(item_id)
            notes.append(
                f"必填项 {item_id} 声明的证据文件 {item.evidence} "
                "未能在材料清单中定位")
            continue
        report.provided_ids.append(item_id)
    for item in items:
        if item.item_id not in report.required_ids:
            report.extra_ids.append(item.item_id)
            notes.append(f"录入材料含登记清单之外的提交项：{item.item_id}")
    if report.pending_ids:
        report.status = STATUS_PENDING
    else:
        report.status = STATUS_COMPLETE
    return report


# ---------------------------------------------------------------------------
# 10. 核心算法五：材料与上游交叉核对
# ---------------------------------------------------------------------------


def check_materials(materials: Sequence[MaterialItem]) -> dict[str, Any]:
    """核对材料清单本身：哈希格式、present 状态与缺登记项。"""
    hash_invalid = [item.name for item in materials if not item.hash_format_ok()]
    absent = [item.name for item in materials if not item.present]
    return {
        "total": len(materials),
        "hash_format_invalid": hash_invalid,
        "absent": absent,
        "all_hashes_valid": not hash_invalid,
        "all_present": not absent,
    }


def cross_check_upstream_materials(
    materials: Sequence[MaterialItem],
    upstream_names: Sequence[str],
    *,
    upstream_available: bool = True,
) -> dict[str, Any]:
    """把提交材料清单与上游材料包的文件名逐一对照。

    上游不可用时无法核对，此时**不得**把材料判为缺失——那会把「没有可比对的
    基准」误报成「材料不见了」。此时只如实记录 unverifiable 与原因。
    """
    available = {name.replace("\\", "/") for name in upstream_names}
    matched: list[str] = []
    missing: list[str] = []
    if not upstream_available:
        return {
            "matched": matched,
            "missing": missing,
            "matched_total": 0,
            "missing_total": 0,
            "all_matched": False,
            "verifiable": False,
            "detail": "上游材料包不可用，未做文件名对照（不据此判定材料缺失）",
        }
    for material in materials:
        name = material.name.replace("\\", "/")
        hit = name in available
        if not hit:
            for candidate in available:
                if candidate.endswith("/" + name) or name.endswith("/" + candidate):
                    hit = True
                    break
        (matched if hit else missing).append(material.name)
    return {
        "matched": matched,
        "missing": missing,
        "matched_total": len(matched),
        "missing_total": len(missing),
        "all_matched": not missing,
        "verifiable": True,
        "detail": "已按上游材料包文件名逐项对照",
    }


# ---------------------------------------------------------------------------
# 11. 纯标准库 PDF 1.4 写入器
# ---------------------------------------------------------------------------


def ascii_transliterate(value: Any) -> str:
    """把非 ASCII 字符确定性转写为 ``[U+XXXX]`` / ``[U+XXXXXXXX]``。

    Helvetica/WinAnsi 无法呈现 CJK，因此 PDF 内容流只承载 ASCII。该转写
    是一一对应、可逆的（见 ``ascii_restore``），不是省略、截断或占位。
    """
    out: list[str] = []
    for ch in _as_text(value):
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            out.append(ch)
        elif code <= 0xFFFF:
            out.append(f"[U+{code:04X}]")
        else:
            out.append(f"[U+{code:08X}]")
    return "".join(out)


def ascii_restore(value: Any) -> str:
    """``ascii_transliterate`` 的逆运算，供自测验证往返一致。"""
    return UNICODE_TAG_RE.sub(
        lambda match: chr(int(match.group(1), 16)), _as_text(value))


def pdf_escape(value: Any) -> str:
    """转义 PDF 字面字符串：``\\`` ``(`` ``)`` 加反斜杠，控制字符剔除。"""
    out: list[str] = []
    for ch in _as_text(value):
        if ch == "\\":
            out.append("\\\\")
        elif ch == "(":
            out.append("\\(")
        elif ch == ")":
            out.append("\\)")
        elif 0x20 <= ord(ch) <= 0x7E:
            out.append(ch)
        else:
            out.append(" ")
    return "".join(out)


def wrap_for_pdf(value: Any, width: int) -> list[str]:
    """按 PDF 安全字符宽度把一行折成多行；片段不��从中间切开。"""
    if width < 1:
        raise PDFBuildError(f"折行宽度必须为正整数，收到 {width}")
    tokens = [pdf_escape(ch) for ch in ascii_transliterate(value)]
    if not tokens:
        return [""]
    lines: list[str] = []
    current = ""
    for token in tokens:
        if current and len(current) + len(token) > width:
            lines.append(current)
            current = token
        else:
            current += token
    lines.append(current)
    return lines


def pdf_line_style(line: str) -> tuple[str, str]:
    """按行首标记决定字体：标题与���节用 F2，其余用 F1。"""
    for marker in (PDF_TITLE_MARKER, PDF_SECTION_MARKER):
        if line.startswith(marker):
            return "F2", line[len(marker):]
    return "F1", line


def build_content_stream(page_lines: Sequence[str], *,
                         font_size: int = PDF_FONT_SIZE,
                         leading: int = PDF_LEADING,
                         margin_left: int = PDF_MARGIN_LEFT,
                         top_y: int = PDF_TOP_Y) -> bytes:
    """装配一页内容流：BT / Tf / TL / Tm，逐行 Tj 并用 T* 换行，ET 收尾。"""
    if font_size < 1 or leading < 1:
        raise PDFBuildError("字号与行距必须为正整数")
    parts: list[str] = [
        "BT",
        f"/F1 {font_size} Tf",
        f"{leading} TL",
        f"1 0 0 1 {margin_left} {top_y} Tm",
    ]
    current_font = "F1"
    for index, raw in enumerate(page_lines):
        font, text = pdf_line_style(raw)
        safe = pdf_escape(text if text else " ")
        if font != current_font:
            parts.append(f"/{font} {font_size} Tf")
            current_font = font
        if index:
            parts.append("T*")
        parts.append(f"({safe}) Tj")
    parts.append("ET")
    return "\n".join(parts).encode("ascii")


def paginate_lines(lines: Sequence[str], per_page: int) -> list[list[str]]:
    """按每页行数切分物理行；空输入返回单页空列表。"""
    if per_page < 1:
        raise PDFBuildError(f"每页行数必须为正整数，收到 {per_page}")
    source = list(lines)
    if not source:
        return [[]]
    return [source[index:index + per_page]
            for index in range(0, len(source), per_page)]


def assemble_pdf(bodies: Mapping[int, bytes],
                 total_objects: int,
                 *,
                 root_id: int,
                 info_id: int,
                 page_count: int,
                 title: str = "",
                 author: str = "") -> PDFDocument:
    """把对象体装配成完整 PDF 字节，并计算真实字节偏移 xref 表。

    字节布局：``%PDF-1.4`` → 二进制标记注释 → 各对象 → ``xref`` → 每对象
    10 位偏移 → ``trailer`` → ``startxref`` → ``%%EOF``。每个对象的偏移在
    写入前用 ``len(buf)`` 精确记录，保证 xref 与字节位置严格一致。
    """
    if total_objects < 6:
        raise PDFBuildError(f"对象数不足：{total_objects}")
    for oid in range(1, total_objects + 1):
        if oid not in bodies:
            raise PDFBuildError(f"对象体字典缺号：{oid}")
    buf = bytearray()
    buf += PDF_HEADER
    buf += PDF_COMMENT
    offsets: dict[int, int] = {}
    for oid in range(1, total_objects + 1):
        offsets[oid] = len(buf)
        buf += f"{oid} 0 obj\n".encode("ascii")
        buf += bodies[oid]
        buf += b"\nendobj\n"
    xref_offset = len(buf)
    buf += f"xref\n0 {total_objects + 1}\n".encode("ascii")
    buf += b"0000000000 65535 f \n"
    for oid in range(1, total_objects + 1):
        buf += f"{offsets[oid]:010d} 00000 n \n".encode("ascii")
    buf += b"trailer\n"
    trailer = f"<< /Size {total_objects + 1} /Root {root_id} 0 R"
    if info_id:
        trailer += f" /Info {info_id} 0 R"
    trailer += " >>\n"
    buf += trailer.encode("ascii")
    buf += b"startxref\n"
    buf += f"{xref_offset}\n".encode("ascii")
    buf += b"%%EOF\n"
    return PDFDocument(
        payload=bytes(buf),
        object_offsets=offsets,
        xref_offset=xref_offset,
        object_count=total_objects,
        size=total_objects + 1,
        root_id=root_id,
        info_id=info_id,
        page_count=page_count,
        title=title,
        author=author,
    )


def pdf_date_string(value: Any) -> str:
    """生成 PDF /CreationDate 所需的 D:YYYYMMDDHHmmSSZ 格式（UTC）。"""
    raw = _as_text(value).strip()
    moment: datetime | None = None
    if raw:
        try:
            moment = parse_timestamp(raw)
        except TimestampParseError:
            moment = None
    if moment is None:
        moment = datetime.now(timezone.utc)
    return to_utc(moment).strftime("D:%Y%m%d%H%M%SZ")


def build_pdf_document(lines: Sequence[str], *,
                       title: str,
                       author: str,
                       creation_date: str = "",
                       line_width: int = PDF_LINE_WIDTH,
                       lines_per_page: int = PDF_LINES_PER_PAGE,
                       font_size: int = PDF_FONT_SIZE,
                       leading: int = PDF_LEADING,
                       margin_left: int = PDF_MARGIN_LEFT,
                       top_y: int = PDF_TOP_Y) -> PDFDocument:
    """从逻辑行生成完整合法 PDF 1.4 文档。"""
    if not lines:
        raise PDFBuildError("回执逻辑行为空，拒绝生成空壳 PDF")
    physical: list[str] = []
    for logical in lines:
        physical.extend(wrap_for_pdf(logical, line_width))
    pages = paginate_lines(physical, lines_per_page)
    page_count = len(pages)
    catalog_id, pages_id = 1, 2
    font_id, bold_font_id, info_id = 3, 4, 5
    page_ids = [6 + index for index in range(page_count)]
    content_ids = [6 + page_count + index for index in range(page_count)]
    total_objects = 5 + 2 * page_count

    bodies: dict[int, bytes] = {}
    bodies[catalog_id] = PDF_CATALOG_BODY
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    bodies[pages_id] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>"
    ).encode("ascii")
    bodies[font_id] = PDF_FONT_BODY
    bodies[bold_font_id] = PDF_FONT_BOLD_BODY
    for index, page_id in enumerate(page_ids):
        content_id = content_ids[index]
        bodies[page_id] = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PDF_PAGE_WIDTH} {PDF_PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 {font_id} 0 R "
            f"/F2 {bold_font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        stream = build_content_stream(
            pages[index], font_size=font_size, leading=leading,
            margin_left=margin_left, top_y=top_y)
        bodies[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream + b"\nendstream"
        )
    bodies[info_id] = (
        f"<< /Title ({pdf_escape(ascii_transliterate(title))}) "
        f"/Author ({pdf_escape(ascii_transliterate(author))}) "
        f"/Producer ({pdf_escape(ascii_transliterate(PDF_PRODUCER))}) "
        f"/Creator (Step090-Submission) "
        f"/CreationDate ({pdf_date_string(creation_date)}) >>"
    ).encode("ascii")
    return assemble_pdf(bodies, total_objects, root_id=catalog_id,
                        info_id=info_id, page_count=page_count,
                        title=title, author=author)


def pdf_object_offsets(payload: bytes) -> dict[int, int]:
    """从 PDF 字节解析 xref 表，返回 {对象号: 字节偏移}。"""
    offsets: dict[int, int] = {}
    match = re.search(rb"startxref\s+(\d+)\s+%%EOF", payload)
    if not match:
        return offsets
    start = int(match.group(1))
    if start >= len(payload) or payload[start:start + 4] != b"xref":
        return offsets
    segment = payload[start:].split(b"\n")
    if len(segment) < 3 or segment[0].strip() != b"xref":
        return offsets
    head = segment[1].split()
    if len(head) != 2:
        return offsets
    first, count = int(head[0]), int(head[1])
    for index in range(count):
        position = 2 + index
        if position >= len(segment):
            break
        parts = segment[position].split()
        if len(parts) >= 3 and parts[2] == b"n":
            offsets[first + index] = int(parts[0])
    return offsets


def validate_pdf_bytes(payload: bytes) -> dict[str, Any]:
    """字节级校验 PDF 合法性：头、xref、trailer、startxref、偏移、长度、页数。

    断言是可失败的：偏移写错则 ``object_offsets_valid`` 为 False；startxref
    指错位置则 ``startxref_offset_valid`` 为 False。自测中含负例。
    """
    checks: dict[str, Any] = {
        "nonempty": len(payload) > 0,
        "header_ok": payload.startswith(b"%PDF-1.4"),
        "comment_ok": PDF_COMMENT in payload,
        "eof_ok": payload.rstrip(b"\r\n \t").endswith(b"%%EOF"),
        "xref_keyword_ok": b"\nxref\n" in payload,
        "trailer_ok": b"\ntrailer\n" in payload,
        "startxref_keyword_ok": b"\nstartxref\n" in payload,
        "catalog_ok": b"/Type /Catalog" in payload,
        "pages_ok": b"/Type /Pages" in payload,
        "page_ok": b"/Type /Page " in payload,
        "font_ok": b"/BaseFont /Helvetica" in payload,
        "font_bold_ok": b"/BaseFont /Helvetica-Bold" in payload,
        "stream_ok": b"stream\n" in payload and b"endstream" in payload,
        "text_operator_ok": b") Tj" in payload,
        "content_operators_ok": b"BT" in payload and b"ET" in payload
        and b" Tf" in payload and b"Tm" in payload,
    }
    try:
        payload.decode("ascii")
        checks["ascii_decodable"] = True
    except UnicodeDecodeError:
        checks["ascii_decodable"] = False

    startxref_value = -1
    startxref_ok = False
    match = re.search(rb"startxref\s+(\d+)", payload)
    if match:
        startxref_value = int(match.group(1))
        startxref_ok = (0 <= startxref_value < len(payload)
                        and payload[startxref_value:startxref_value + 4] == b"xref")
    checks["startxref_value"] = startxref_value
    checks["startxref_offset_valid"] = startxref_ok

    header = re.search(rb"xref\n0 (\d+)\n", payload)
    object_count = 0
    entries_ok = False
    offsets_ok = False
    offsets: dict[int, int] = {}
    if header:
        count = int(header.group(1))
        object_count = count - 1
        base = header.end()
        entries = payload[base:base + count * 20]
        if len(entries) == count * 20:
            entries_ok = True
            all_ok = True
            for index in range(count):
                entry = entries[index * 20:(index + 1) * 20]
                if index == 0:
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
                offsets[index] = offset
                marker = f"{index} 0 obj".encode("ascii")
                if payload[offset:offset + len(marker)] != marker:
                    all_ok = False
            offsets_ok = all_ok
    checks["xref_entries_valid"] = entries_ok
    checks["object_offsets_valid"] = offsets_ok
    checks["object_count"] = object_count

    size_match = re.search(rb"/Size (\d+)", payload)
    declared_size = int(size_match.group(1)) if size_match else -1
    checks["declared_size"] = declared_size
    checks["size_matches"] = declared_size == object_count + 1

    length_ok = True
    stream_count = 0
    for stream_match in re.finditer(rb"/Length (\d+) >>\nstream\n", payload):
        declared = int(stream_match.group(1))
        start = stream_match.end()
        segment = payload[start:start + declared]
        tail = payload[start + declared:start + declared + 10]
        stream_count += 1
        if len(segment) != declared or not tail.startswith(b"\nendstream"):
            length_ok = False
    checks["length_fields_consistent"] = length_ok and stream_count > 0
    checks["stream_count"] = stream_count

    count_match = re.search(rb"/Count (\d+)", payload)
    page_declared = int(count_match.group(1)) if count_match else -1
    checks["page_count_declared"] = page_declared
    checks["page_count_matches_streams"] = page_declared == stream_count
    checks["page_objects"] = payload.count(b"/Type /Page ")

    endobj_count = payload.count(b"\nendobj\n")
    checks["endobj_count"] = endobj_count
    checks["endobj_count_matches"] = endobj_count == object_count

    bool_keys = [key for key, value in checks.items() if isinstance(value, bool)]
    checks["all_ok"] = all(bool(checks[key]) for key in bool_keys)
    return checks


def pdf_layout_record(document: PDFDocument,
                      validation: Mapping[str, Any]) -> dict[str, Any]:
    """生成可复核的 PDF 布局记录（不含大段 base64 正文）。"""
    return {
        "byte_length": document.byte_length,
        "page_count": document.page_count,
        "object_count": document.object_count,
        "size": document.size,
        "root_id": document.root_id,
        "info_id": document.info_id,
        "xref_offset": document.xref_offset,
        "object_offsets": {str(key): int(value) for key, value
                           in sorted(document.object_offsets.items())},
        "title": document.title,
        "author": document.author,
        "validation": dict(validation),
        "statement": (
            "PDF 由纯标准库装配：Catalog/Pages/Page/Contents/Font(Helvetica) "
            "对象齐备，xref 偏移按写入前字节长度精确计算，可由 "
            "validate_pdf_bytes 独立复算；非 ASCII 正文以可逆 [U+XXXX] "
            "转写进内容流，完整中文全文见同名 .md。"),
    }


# ---------------------------------------------------------------------------
# 12. 回执内容渲染
# ---------------------------------------------------------------------------


def receipt_logical_lines(bundle: ReceiptBundle,
                           material_summary: Mapping[str, Any],
                           upstream_summary: Mapping[str, Any]) -> list[str]:
    """把回执内容渲染成 PDF 逻辑行（随后由 wrap_for_pdf 转写并折行）。"""
    record = bundle.record
    consistency = bundle.consistency
    lines: list[str] = []
    lines.append("# SUBMISSION RECEIPT / 投稿回执")
    lines.append(f"Step 090 submission | Venue: {record.venue}")
    lines.append(f"Submission system: {record.venue_system or 'not recorded'}")
    lines.append(f"Manuscript title: {record.manuscript_title}")
    lines.append(f"Manuscript number: {record.manuscript_number or 'PENDING'}")
    lines.append(f"Receipt id: {record.receipt_id or 'PENDING'}")
    lines.append(f"Submitted at: {record.submitted_at or 'PENDING'}")
    lines.append(f"Material finalized at: {record.finalized_at or 'PENDING'}")
    lines.append(f"Receipt issued at: {record.receipt_issued_at or 'PENDING'}")
    lines.append(f"Submitter: {record.submitter or 'PENDING'}")
    lines.append(f"Correspondence email: {record.correspondence_email or 'PENDING'}")
    lines.append(f"Submission status: {record.status or 'PENDING'}")
    lines.append(f"Human gate: {record.human_gate_state()}")
    lines.append(f"Data origin: {bundle.data_origin} | Mode: {bundle.mode}")
    lines.append(f"Generated at: {bundle.generated_at}")
    lines.append(f"Fingerprint: {bundle.fingerprint}")
    lines.append("")
    lines.append("## OFFLINE NOTICE / 离线声明")
    lines.append(OFFLINE_TAG)
    lines.append(OFFLINE_STATEMENT)
    lines.append(ARCHIVE_STATEMENT)
    lines.append("")
    lines.append("## AUTHORS AND CONTRIBUTIONS / 作者与贡献声明")
    lines.append(f"Author total: {len(bundle.authors)} | "
                 f"Contribution entries: {len(bundle.contributions)}")
    lines.append(f"Consistency verdict: "
                 f"{'consistent' if consistency.consistent else 'inconsistent'}")
    lines.append(f"Order observed: {', '.join(consistency.order_observed) or 'none'}")
    lines.append(f"Order consistent: {consistency.order_consistent}")
    for row in consistency.rows:
        lines.append(
            f"  [{row.author_order}] {row.author_name} | {row.status} "
            f"| entry {row.matched_entry_index} | sim {row.similarity} "
            f"| roles missing: {', '.join(row.roles_missing) or 'none'}")
    lines.append(f"Authors absent from statement text: "
                 f"{', '.join(consistency.authors_absent_from_text) or 'none'}")
    lines.append(f"Orphan contribution entries: "
                 f"{consistency.orphan_entry_indexes or 'none'}")
    lines.append("")
    lines.append("## TIMELINE / 提交时序")
    lines.append(f"Timeline status: {bundle.timeline.status}")
    lines.append(f"Submitted after finalized: "
                 f"{bundle.timeline.submitted_after_finalized}")
    lines.append(f"Gap: {bundle.timeline.gap_seconds} s "
                 f"({format_duration(bundle.timeline.gap_seconds)})")
    for issue in bundle.timeline.issues:
        lines.append(f"  - {issue}")
    lines.append("")
    lines.append("## MANUSCRIPT NUMBER / 稿件编号")
    lines.append(f"Value: {bundle.number.value or 'PENDING'}")
    lines.append(f"Charset ok: {bundle.number.charset_ok} | "
                 f"Length ok: {bundle.number.length_ok} | "
                 f"Has digit: {bundle.number.has_digit}")
    lines.append(f"Unique: {bundle.number.unique_ok}")
    for issue in bundle.number.issues:
        lines.append(f"  - {issue}")
    lines.append("")
    lines.append("## REQUIRED SUBMISSION ITEMS / 必填提交项")
    lines.append(f"Completeness status: {bundle.completeness.status} "
                 f"({len(bundle.completeness.provided_ids)}/"
                 f"{len(bundle.completeness.required_ids)} provided)")
    for note in bundle.completeness.notes:
        lines.append(f"  - {note}")
    lines.append("")
    lines.append("## MATERIALS / 随稿材料")
    lines.append(f"Material total: {material_summary.get('total', 0)} | "
                 f"Hash formats valid: {material_summary.get('all_hashes_valid')}")
    for material in bundle.materials:
        lines.append(f"  - {material.name} | present={material.present} "
                     f"| sha256={material.sha256[:16]}...")
    lines.append("")
    lines.append("## UPSTREAM PACKAGE / 上游材料包")
    lines.append(f"Step 089 available: {upstream_summary.get('available')}")
    lines.append(f"Path: {upstream_summary.get('path') or 'not available'}")
    lines.append(f"Cross check verifiable: "
                 f"{upstream_summary.get('verifiable')}")
    lines.append(f"Material names matched: "
                 f"{upstream_summary.get('matched_total', 0)} | "
                 f"missing: {upstream_summary.get('missing_total', 0)}")
    lines.append(f"Cross check detail: {upstream_summary.get('detail', '')}")
    for name in upstream_summary.get("missing", [])[:10]:
        lines.append(f"  - missing upstream file: {name}")
    lines.append("")
    lines.append("## DISCLAIMERS / 边界声明")
    lines.append("1. 本程序没有替作者投稿，也没有联网访问任何投稿系统。")
    lines.append("2. 稿件编号与回执字段来自研究者录入，程序只做核对与归档。")
    lines.append("3. 一致性核对只证明录入材料内部自洽，不代表已通过审稿。")
    lines.append("4. 人工闸门状态以研究者签认为准，程序不代为批准。")
    return lines


def render_receipt_markdown(bundle: ReceiptBundle,
                             material_summary: Mapping[str, Any],
                             upstream_summary: Mapping[str, Any],
                             pdf_validation: Mapping[str, Any]) -> str:
    """渲染同名中文全文 .md，便于人工逐条复核回执内容。"""
    record = bundle.record
    consistency = bundle.consistency
    lines: list[str] = []
    lines.append("# 090 投稿回执（Submission Receipt）")
    lines.append("")
    lines.append(f"> 本文件是 `{ARTIFACT_MAIN}` 的中文全文，二者内容同源。")
    lines.append("")
    lines.append("## 1. 归档声明")
    lines.append("")
    lines.append(f"- 离线声明标记：`{OFFLINE_TAG}`")
    lines.append(f"- {OFFLINE_STATEMENT}")
    lines.append(f"- {ARCHIVE_STATEMENT}")
    lines.append(f"- 数据来源：{bundle.data_origin}；运行模式：{bundle.mode}")
    lines.append(f"- 归档时间（UTC）：{bundle.generated_at}")
    lines.append(f"- 归档指纹（SHA-256）：{bundle.fingerprint}")
    lines.append("")
    lines.append("## 2. 投稿记录")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["目标期刊", record.venue or "PENDING"],
         ["投稿系统", record.venue_system or "PENDING"],
         ["稿件标题", record.manuscript_title or "PENDING"],
         ["稿件编号", record.manuscript_number or "PENDING"],
         ["回执编号", record.receipt_id or "PENDING"],
         ["材料定稿时间", record.finalized_at or "PENDING"],
         ["投稿时间", record.submitted_at or "PENDING"],
         ["回执签发时间", record.receipt_issued_at or "PENDING"],
         ["提交人", record.submitter or "PENDING"],
         ["通信邮箱", record.correspondence_email or "PENDING"],
         ["投稿状态", record.status or "PENDING"],
         ["人工闸门", record.human_gate_state()],
         ["人工确认人", record.human_confirmed_by or "PENDING"],
         ["人工确认时间", record.human_confirmed_at or "PENDING"]],
    ))
    lines.append("## 3. 作者—贡献声明一致性核对")
    lines.append("")
    lines.append(f"- 一致性判定：{'一致' if consistency.consistent else '不一致'}")
    lines.append(f"- 署名顺序与贡献声明出现顺序一致：{consistency.order_consistent}")
    lines.append(f"- 贡献声明中出现的作者顺序：{', '.join(consistency.order_observed) or '无'}")
    lines.append(f"- 未匹配到贡献条目的作者：{', '.join(consistency.missing_author_ids) or '无'}")
    lines.append(f"- 无作者认领的贡献条目：{consistency.orphan_entry_indexes or '无'}")
    lines.append(f"- 未出现在贡献声明正文中的作者：{', '.join(consistency.authors_absent_from_text) or '无'}")
    lines.append(f"- 贡献角色存在缺口的作者：{', '.join(consistency.role_gap_author_ids) or '无'}")
    lines.append(f"- 姓名以模糊匹配命中的作者：{', '.join(consistency.fuzzy_matches) or '无'}")
    lines.append("")
    lines.append(io.markdown_table(
        ["顺序", "作者编号", "姓名", "匹配状态", "贡献条目", "相似度",
         "声明角色", "缺角色", "出现在正文", "邮箱有效", "通信作者"],
        [[row.author_order, row.author_id or "-", row.author_name,
          row.status, row.matched_entry_index,
          f"{row.similarity:.4f}",
          ", ".join(row.roles_declared) or "-",
          ", ".join(row.roles_missing) or "无",
          "是" if row.name_in_statement_text else "否",
          "是" if row.email_present else "否",
          "是" if row.corresponding else "否"]
         for row in consistency.rows],
    ))
    lines.append("## 4. 提交时序核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["检查项", "结果"],
        [["时序状态", bundle.timeline.status],
         ["投稿时间不早于定稿时间", bundle.timeline.submitted_after_finalized],
         ["回执签发不早于投稿时间", bundle.timeline.receipt_after_submitted],
         ["定稿到投稿的时间差（秒）", bundle.timeline.gap_seconds],
         ["时间差（可读）", format_duration(bundle.timeline.gap_seconds)],
         ["问题条数", len(bundle.timeline.issues)]],
    ))
    for issue in bundle.timeline.issues:
        lines.append(f"- {issue}")
    lines.append("")
    lines.append("## 5. 稿件编号核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["检查项", "结果"],
        [["编号取值", bundle.number.value or "PENDING"],
         ["非空", bundle.number.present],
         ["字符集合规", bundle.number.charset_ok],
         ["长度合规", bundle.number.length_ok],
         ["含数字", bundle.number.has_digit],
         ["与历史编号不重复", bundle.number.unique_ok],
         ["状态", bundle.number.status]],
    ))
    for issue in bundle.number.issues:
        lines.append(f"- {issue}")
    lines.append("")
    lines.append("## 6. 必填提交项齐全性")
    lines.append("")
    lines.append(io.markdown_table(
        ["提交项", "名称", "状态", "证据", "说明"],
        [[item.item_id, ITEM_LABELS.get(item.item_id, item.item_id),
          item.status, item.evidence or "-", item.detail or "-"]
         for item in bundle.items],
    ))
    lines.append(f"- 齐全性判定：{bundle.completeness.status}"
                 f"（已提供 {len(bundle.completeness.provided_ids)}/"
                 f"{len(bundle.completeness.required_ids)}）")
    for note in bundle.completeness.notes:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("## 7. 随稿材料与上游交叉核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["材料", "已提交", "SHA-256（前 16 位）", "哈希格式合规"],
        [[material.name, "是" if material.present else "否",
          material.sha256[:16] or "-",
          "是" if material.hash_format_ok() else "否"]
         for material in bundle.materials],
    ))
    lines.append(f"- 上游 089 材料包可用：{upstream_summary.get('available')}")
    lines.append(f"- 上游路径：{upstream_summary.get('path') or '不可用'}")
    lines.append(f"- 材料名对照可执行：{upstream_summary.get('verifiable')}"
                 f"（说明：{upstream_summary.get('detail', '')}）")
    lines.append(f"- 与上游文件名对上：{upstream_summary.get('matched_total', 0)}；"
                 f"未对上：{upstream_summary.get('missing_total', 0)}")
    lines.append("")
    lines.append("## 8. PDF 字节级校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验项", "结果"],
        [[key, value] for key, value in sorted(pdf_validation.items())
         if isinstance(value, bool)],
    ))
    lines.append("")
    lines.append("## 9. 边界声明")
    lines.append("")
    lines.append("1. 本程序未联网投稿，未访问任何投稿系统，未代替作者完成提交。")
    lines.append("2. 稿件编号与回执字段由研究者录入；程序只做核对、归档与留痕。")
    lines.append("3. 本地一致性核对不等于期刊已受理，更不等于审稿通过。")
    lines.append("4. 人工闸门的最终放行由作者/通讯作者本人确认。")
    lines.append("")
    return "\n".join(lines)


def checklist_rows(bundle: ReceiptBundle) -> list[dict[str, Any]]:
    """必填提交项核对清单（CSV 明细）。"""
    by_id = {item.item_id: item for item in bundle.items}
    rows: list[dict[str, Any]] = []
    for item_id in bundle.completeness.required_ids:
        item = by_id.get(item_id)
        if item is None:
            rows.append({
                "item_id": item_id,
                "label": ITEM_LABELS.get(item_id, item_id),
                "status": ITEM_STATUS_PENDING,
                "detail": "录入材料中未登记该提交项",
                "evidence": "",
                "evidence_resolved": "0",
                "required": "1",
            })
            continue
        rows.append({
            "item_id": item_id,
            "label": ITEM_LABELS.get(item_id, item_id),
            "status": item.status,
            "detail": item.detail,
            "evidence": item.evidence,
            "evidence_resolved": "1" if _resolve_evidence(
                item.evidence, bundle.materials) else "0",
            "required": "1",
        })
    for item_id in bundle.completeness.extra_ids:
        rows.append({
            "item_id": item_id,
            "label": ITEM_LABELS.get(item_id, item_id),
            "status": item.status,
            "detail": "登记清单之外的提交项（仅留痕，不计入齐全性分母）",
            "evidence": item.evidence,
            "evidence_resolved": "1" if _resolve_evidence(
                item.evidence, bundle.materials) else "0",
            "required": "0",
        })
    return rows


def author_map_rows(bundle: ReceiptBundle) -> list[dict[str, Any]]:
    """作者—贡献映射明细（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.consistency.rows:
        rows.append({
            "author_order": row.author_order,
            "author_id": row.author_id,
            "author_name": row.author_name,
            "match_status": row.status,
            "matched_entry_index": row.matched_entry_index,
            "matched_author_name": row.matched_author_name,
            "similarity": f"{row.similarity:.4f}",
            "roles_declared": "; ".join(row.roles_declared),
            "roles_in_statement": "; ".join(row.roles_in_statement),
            "roles_missing": "; ".join(row.roles_missing),
            "name_in_statement_text": "1" if row.name_in_statement_text else "0",
            "email_present": "1" if row.email_present else "0",
            "corresponding": "1" if row.corresponding else "0",
        })
    return rows


def render_receipt_json(bundle: ReceiptBundle,
                         material_summary: Mapping[str, Any],
                         upstream_summary: Mapping[str, Any],
                         pdf_validation: Mapping[str, Any],
                         overall_state: str) -> dict[str, Any]:
    """结构化回执（JSON 载荷）。"""
    payload = bundle.to_dict()
    payload["overall_state"] = overall_state
    payload["human_gate_state"] = bundle.record.human_gate_state()
    payload["material_check"] = dict(material_summary)
    payload["upstream_cross_check"] = dict(upstream_summary)
    payload["pdf_validation"] = dict(pdf_validation)
    payload["disclaimers"] = [
        OFFLINE_STATEMENT,
        ARCHIVE_STATEMENT,
        "稿件编号与回执字段由研究者录入，程序不代填、不推断、不编造。",
        "人工闸门放行由作者本人确认，程序只记录确认事实。",
    ]
    payload["offline_tag"] = OFFLINE_TAG
    return payload


def render_verification_payload(bundle: ReceiptBundle,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                overall_state: str) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "overall_state": overall_state,
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "requires_human": True,
        "human_gate_state": bundle.record.human_gate_state(),
        "offline": True,
        "offline_tag": OFFLINE_TAG,
        "note": (
            "本步只做投稿记录的一致性核对与回执归档：没有联网、没有代替作者"
            "提交、没有编造稿件编号；所有结论均可由本文件与产物复算得到。"),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录（写入产物目录，便于人工复看）。"""
    passed = sum(1 for case in cases if case.get("passed"))
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": [dict(case) for case in cases],
    }


# ---------------------------------------------------------------------------
# 13. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取录入的投稿记录材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读 089 产物（可选）；缺失不算失败，如实记 available=false + 原因。"""
    spec = spec_of(UPSTREAM_STEP)
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    if view is None:
        return {
            "step": UPSTREAM_STEP,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": False,
            "path": "",
            "sha256": "",
            "file_count": 0,
            "file_names": [],
            "detail": "",
            "reason": (f"上游 {UPSTREAM_STEP:03d} 产物不存在（按可选输入处理，"
                       "不推断其内容）"),
        }
    names: list[str] = []
    digest = ""
    detail = ""
    try:
        files = [path for path in view.path.rglob("*")
                 if path.is_file() and not path.name.startswith(".")]
        names = sorted(
            path.relative_to(view.path).as_posix() for path in files)
        digest = io.sha256_bytes("".join(
            io.sha256_file(path) for path in files).encode("ascii"))
        detail = f"目录型上游，含 {len(files)} 个文件"
    except (OSError, ValueError) as exc:
        detail = f"上游读取失败：{exc}"
    return {
        "step": UPSTREAM_STEP,
        "label": spec.slug,
        "artifact": spec.artifact_rel,
        "available": True,
        "path": _relative_to_root(view.path),
        "sha256": digest,
        "file_count": len(names),
        "file_names": names,
        "detail": detail,
        "reason": "",
    }


# ---------------------------------------------------------------------------
# 14. 组装回执
# ---------------------------------------------------------------------------


def build_bundle(parsed: Mapping[str, Any],
                 *,
                 upstream: Mapping[str, Any] | None = None,
                 threshold: float = NAME_MATCH_THRESHOLD,
                 generated_at: str = "",
                 mode: str = "real",
                 data_origin: str = DATA_ORIGIN_REAL) -> ReceiptBundle:
    """把解析结果装配成回执结论集合（全部计算在此完成）。"""
    record: SubmissionRecord = parsed["record"]
    authors: list[AuthorRecord] = list(parsed["authors"])
    contributions: list[ContributionEntry] = list(parsed["contributions"])
    contribution_text: str = parsed["contribution_text"]
    materials: list[MaterialItem] = list(parsed["materials"])
    items: list[SubmissionItem] = list(parsed["items"])

    consistency = match_contributions(
        authors, contributions, statement_text=contribution_text,
        threshold=threshold)
    timeline = check_timeline(record)
    number = check_manuscript_number(record.manuscript_number,
                                     record.prior_numbers)
    completeness = check_completeness(items, materials)

    upstream_info = dict(upstream or {})
    upstream_names = _as_text_list(upstream_info.get("file_names"))
    upstream_available = _as_bool(upstream_info.get("available"), default=False)
    cross = cross_check_upstream_materials(
        materials, upstream_names, upstream_available=upstream_available)
    upstream_info["cross_check"] = cross

    bundle = ReceiptBundle(
        record=record,
        authors=authors,
        contributions=contributions,
        contribution_text=contribution_text,
        materials=materials,
        items=items,
        consistency=consistency,
        timeline=timeline,
        number=number,
        completeness=completeness,
        upstream=upstream_info,
        generated_at=generated_at or io.utc_now_iso(),
        mode=mode,
        data_origin=data_origin,
    )
    bundle.fingerprint = sha256_obj({
        "record": record.to_dict(),
        "authors": [item.to_dict() for item in authors],
        "contributions": [item.to_dict() for item in contributions],
        "materials": [item.to_dict() for item in materials],
        "items": [item.to_dict() for item in items],
        "consistency": consistency.to_dict(),
        "timeline": timeline.to_dict(),
        "number": number.to_dict(),
        "completeness": completeness.to_dict(),
    })
    return bundle


# ---------------------------------------------------------------------------
# 15. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。

    比较在原始值上进行；落盘前把不可 JSON 序列化的值（如 datetime 的
    tzinfo）折成可读字符串，保证自测记录能直接写进 JSON 产物。
    """
    passed = bool(actual == expected)
    return {
        "name": name,
        "passed": passed,
        "actual": _safe_value(actual),
        "expected": _safe_value(expected),
    }


def _safe_value(value: Any) -> Any:
    """把值折成可 JSON 序列化的形式；容器递归处理，标量用 repr 兜底。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(str(item) for item in value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return repr(value)


def _expect_raises(name: str, exc_type: type[BaseException],
                   call: Callable[[], Any]) -> dict[str, Any]:
    """断言调用抛出指定异常；类型不符时如实记录实际类型。"""
    actual = "no_error"
    try:
        call()
    except exc_type as exc:
        actual = type(exc).__name__
    except Exception as exc:  # noqa: BLE001 - 自测需要记录实际抛出的类型
        actual = f"unexpected:{type(exc).__name__}"
    return {
        "name": name,
        "passed": actual == exc_type.__name__,
        "actual": actual,
        "expected": exc_type.__name__,
    }


def _deep_copy(value: Any) -> Any:
    """自测内部的深拷贝：只处理 JSON 结构，保证分支用例互不污染。"""
    if isinstance(value, dict):
        return {key: _deep_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_copy(item) for item in value]
    return value


def _selftest_material() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "submission": {
            "venue": "Journal of Synthetic Examples",
            "venue_system": "Editorial Manager",
            "manuscript_title": "Synthetic Manuscript for Receipt Verification",
            "manuscript_number": "JSE-2026-000417",
            "submitted_at": "2026-11-15T09:42:00+08:00",
            "finalized_at": "2026-11-14T18:20:00+08:00",
            "receipt_issued_at": "2026-11-15T09:45:00+08:00",
            "submitter": "Synth Author A",
            "correspondence_email": "author.a@example.invalid",
            "status": "submitted",
            "receipt_id": "RCPT-20261115-0042",
            "submission_notes": "Synthetic submission record.",
        },
        "authors": [
            {"author_id": "A-01", "name": "Synth Author A",
             "email": "author.a@example.invalid",
             "affiliation": "Institute of Synthetic Studies",
             "order": 1, "corresponding": True,
             "roles": ["conceptualization", "methodology"]},
            {"author_id": "A-02", "name": "Synth Author B",
             "email": "author.b@example.invalid",
             "affiliation": "Institute of Synthetic Studies",
             "order": 2, "corresponding": False,
             "roles": ["data curation"]},
        ],
        "contribution_statement": {
            "text": ("Synth Author A: conceptualization, methodology. "
                     "Synth Author B: data curation."),
            "entries": [
                {"author_id": "A-01", "author_name": "Synth Author A",
                 "roles": ["conceptualization", "methodology"],
                 "text": "Synth Author A: conceptualization, methodology."},
                {"author_id": "A-02", "author_name": "Synth Author B",
                 "roles": ["data curation"],
                 "text": "Synth Author B: data curation."},
            ],
        },
        "materials": [
            {"name": "manuscript.md", "sha256": "a" * 64, "present": True},
            {"name": "references.md", "sha256": "b" * 64, "present": True},
        ],
        "submission_items": [
            {"item_id": item_id, "status": ITEM_STATUS_PROVIDED,
             "detail": "synthetic item", "evidence": ""}
            for item_id in REQUIRED_SUBMISSION_ITEMS
        ],
        "prior_manuscript_numbers": ["JSE-2026-000412"],
        "human_confirmation": {
            "confirmed_by": "",
            "confirmed_at": "",
            "note": "Awaiting manual confirmation by the submitter.",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、时间戳解析、编号核对、作者—贡献
    一致性四条分支（一致 / 作者不符 / 顺序错乱 / 角色缺口）、时序倒置、
    编号缺失与重复、齐全性缺项与 pending 分支、数据模型往返、PDF 字节结构
    与 xref 偏移自校验（含负例）。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本内核（已知参考值） ----
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_known",
                       _round(normalized_similarity("abc", "abd")), 0.6667))
    cases.append(_case("jaro_winkler_martha",
                       _round(jaro_winkler("MARTHA", "MARHTA")), 0.9611))
    cases.append(_case("jaro_winkler_identical",
                       _round(jaro_winkler("abc", "abc")), 1.0))
    cases.append(_case("jaro_similarity_disjoint",
                       _round(jaro_similarity("abc", "xyz")), 0.0))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_name_lowercase",
                       normalize_name("  Synth Author A "), "synth author a"))
    cases.append(_case("normalize_name_strips_punctuation",
                       normalize_name("Synth. Author, A."), "synth. author, a"))
    cases.append(_case("compact_text_removes_spaces",
                       compact_text("Synth Author A"), "synthauthora"))
    cases.append(_case("token_jaccard_identical",
                       _round(token_jaccard("Synth Author A", "Synth Author A")), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       _round(token_jaccard("alpha", "omega")), 0.0))
    cases.append(_case("name_tokens_mixed",
                       name_tokens("Synth 作者 A"), ["synth", "作", "者", "a"]))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("as_bool_true_text", _as_bool("yes"), True))
    cases.append(_case("as_bool_false_text", _as_bool("no"), False))
    cases.append(_case("as_bool_default", _as_bool("不知道", default=True), True))
    cases.append(_case("as_int_from_text", _as_int(" 42 "), 42))
    cases.append(_case("as_int_bad_text", _as_int("4x2", default=-1), -1))
    cases.append(_case("as_text_list_from_string",
                       _as_text_list("a, b ,c"), ["a", "b", "c"]))
    cases.append(_case("format_duration_known",
                       format_duration(3661), "1 小时 1 分 1 秒"))
    cases.append(_case("format_duration_zero", format_duration(0), "0 秒"))

    # ---- B. 时间戳解析 ----
    parsed = parse_timestamp("2026-11-15T09:42:00+08:00")
    cases.append(_case("timestamp_hour", parsed.hour, 9))
    cases.append(_case("timestamp_offset_hours",
                       int(parsed.utcoffset().total_seconds() // 3600), 8))
    cases.append(_case("timestamp_zulu_is_utc",
                       parse_timestamp("2026-11-15T01:42:00Z").tzinfo,
                       timezone.utc))
    cases.append(_case("timestamp_date_only",
                       parse_timestamp("2026-11-15").hour, 0))
    cases.append(_case("timestamp_naive_is_naive",
                       parse_timestamp("2026-11-15 09:42:00").tzinfo, None))
    cases.append(_case("timestamp_minute_precision",
                       parse_timestamp("2026-11-15T09:42").minute, 42))
    cases.append(_case("timestamp_to_utc_shifts",
                       to_utc(parse_timestamp("2026-11-15T09:42:00+08:00")).hour, 1))
    cases.append(_expect_raises(
        "timestamp_invalid_raises", TimestampParseError,
        lambda: parse_timestamp("2026/11/15")))
    cases.append(_expect_raises(
        "timestamp_empty_raises", TimestampParseError,
        lambda: parse_timestamp("")))
    cases.append(_expect_raises(
        "timestamp_bad_day_raises", TimestampParseError,
        lambda: parse_timestamp("2026-02-30")))

    # ---- C. 数据模型往返 ----
    material = _selftest_material()
    parsed_input = parse_input(material)
    record = parsed_input["record"]
    cases.append(_case("parse_author_count", len(parsed_input["authors"]), 2))
    cases.append(_case("parse_contribution_count",
                       len(parsed_input["contributions"]), 2))
    cases.append(_case("parse_material_count", len(parsed_input["materials"]), 2))
    cases.append(_case("parse_item_count", len(parsed_input["items"]),
                       len(REQUIRED_SUBMISSION_ITEMS)))
    cases.append(_case("parse_synthetic_flag", parsed_input["synthetic"], True))
    cases.append(_case("parse_notice_kept",
                       parsed_input["notice"], SELFTEST_NOTICE))
    cases.append(_case("record_roundtrip", SubmissionRecord.from_dict(
        record.to_dict()).to_dict(), record.to_dict()))
    cases.append(_case("author_roundtrip", AuthorRecord.from_dict(
        parsed_input["authors"][0].to_dict()).to_dict(),
        parsed_input["authors"][0].to_dict()))
    cases.append(_case("contribution_roundtrip", ContributionEntry.from_dict(
        parsed_input["contributions"][0].to_dict()).to_dict(),
        parsed_input["contributions"][0].to_dict()))
    cases.append(_case("material_roundtrip", MaterialItem.from_dict(
        parsed_input["materials"][0].to_dict()).to_dict(),
        parsed_input["materials"][0].to_dict()))
    cases.append(_case("item_roundtrip", SubmissionItem.from_dict(
        parsed_input["items"][0].to_dict()).to_dict(),
        parsed_input["items"][0].to_dict()))
    cases.append(_case("timeline_roundtrip", TimelineCheck.from_dict(
        check_timeline(record).to_dict()).to_dict(), check_timeline(record).to_dict()))
    cases.append(_case("number_roundtrip", NumberCheck.from_dict(
        check_manuscript_number("JSE-2026-000417").to_dict()).to_dict(),
        check_manuscript_number("JSE-2026-000417").to_dict()))
    cases.append(_case("completeness_roundtrip", CompletenessReport.from_dict(
        check_completeness(parsed_input["items"],
                           parsed_input["materials"]).to_dict()).to_dict(),
        check_completeness(parsed_input["items"],
                           parsed_input["materials"]).to_dict()))

    # ---- D. 一致性核对：一致分支 ----
    consistent = match_contributions(
        parsed_input["authors"], parsed_input["contributions"],
        statement_text=parsed_input["contribution_text"])
    cases.append(_case("consistency_consistent", consistent.consistent, True))
    cases.append(_case("consistency_missing_empty",
                       consistent.missing_author_ids, []))
    cases.append(_case("consistency_orphans_empty",
                       consistent.orphan_entry_indexes, []))
    cases.append(_case("consistency_order_consistent",
                       consistent.order_consistent, True))
    cases.append(_case("consistency_order_observed",
                       consistent.order_observed, ["A-01", "A-02"]))
    cases.append(_case("consistency_all_names_in_text",
                       consistent.authors_absent_from_text, []))
    cases.append(_case("consistency_role_gap_empty",
                       consistent.role_gap_author_ids, []))
    cases.append(_case("consistency_row_status",
                       consistent.rows[0].status, CONSISTENT_MATCH))
    cases.append(_case("consistency_similarity_exact",
                       consistent.rows[0].similarity, 1.0))

    # ---- E. 一致性核对：作者不符 / 顺序错乱 / 角色缺口 ----
    absent_material = _deep_copy(material)
    absent_material["contribution_statement"]["entries"].pop()
    absent_material["contribution_statement"]["text"] = (
        "Synth Author A: conceptualization, methodology.")
    absent_parsed = parse_input(absent_material)
    absent_report = match_contributions(
        absent_parsed["authors"], absent_parsed["contributions"],
        statement_text=absent_parsed["contribution_text"])
    cases.append(_case("consistency_missing_author_detected",
                       absent_report.missing_author_ids, ["A-02"]))
    cases.append(_case("consistency_missing_author_not_consistent",
                       absent_report.consistent, False))
    cases.append(_case("consistency_absent_from_text",
                       absent_report.authors_absent_from_text, ["A-02"]))

    reversed_material = _deep_copy(material)
    reversed_material["contribution_statement"]["entries"].reverse()
    reversed_material["contribution_statement"]["text"] = (
        "Synth Author B: data curation. "
        "Synth Author A: conceptualization, methodology.")
    reversed_parsed = parse_input(reversed_material)
    reversed_report = match_contributions(
        reversed_parsed["authors"], reversed_parsed["contributions"],
        statement_text=reversed_parsed["contribution_text"])
    cases.append(_case("consistency_reversed_order_detected",
                       reversed_report.order_consistent, False))
    cases.append(_case("consistency_reversed_not_consistent",
                       reversed_report.consistent, False))
    cases.append(_case("consistency_reversed_observed_order",
                       reversed_report.order_observed, ["A-02", "A-01"]))

    gap_material = _deep_copy(material)
    gap_material["contribution_statement"]["entries"][0]["roles"] = [
        "conceptualization"]
    gap_parsed = parse_input(gap_material)
    gap_report = match_contributions(
        gap_parsed["authors"], gap_parsed["contributions"],
        statement_text=gap_parsed["contribution_text"])
    cases.append(_case("consistency_role_gap_detected",
                       gap_report.role_gap_author_ids, ["A-01"]))
    cases.append(_case("consistency_role_gap_roles",
                       gap_report.rows[0].roles_missing, ["methodology"]))

    fuzzy_material = _deep_copy(material)
    fuzzy_material["contribution_statement"]["entries"][1]["author_id"] = ""
    fuzzy_material["contribution_statement"]["entries"][1]["author_name"] = (
        "Synth Auther B")
    fuzzy_parsed = parse_input(fuzzy_material)
    fuzzy_report = match_contributions(
        fuzzy_parsed["authors"], fuzzy_parsed["contributions"],
        statement_text=fuzzy_parsed["contribution_text"])
    cases.append(_case("consistency_fuzzy_matched",
                       fuzzy_report.rows[1].status, CONSISTENT_FUZZY))
    cases.append(_case("consistency_fuzzy_listed",
                       fuzzy_report.fuzzy_matches, ["A-02"]))
    cases.append(_case("consistency_fuzzy_similarity_below_one",
                       0.0 < fuzzy_report.rows[1].similarity < 1.0, True))

    orphan_material = _deep_copy(material)
    orphan_material["contribution_statement"]["entries"].append({
        "author_id": "A-99", "author_name": "Synth Author Z",
        "roles": ["supervision"], "text": "Synth Author Z: supervision."})
    orphan_parsed = parse_input(orphan_material)
    orphan_report = match_contributions(
        orphan_parsed["authors"], orphan_parsed["contributions"],
        statement_text=orphan_parsed["contribution_text"])
    cases.append(_case("consistency_orphan_detected",
                       orphan_report.orphan_entry_indexes, [2]))
    cases.append(_case("consistency_orphan_not_consistent",
                       orphan_report.consistent, False))

    # ---- F. 输入不合规分支 ----
    duplicate_author = _deep_copy(material)
    duplicate_author["authors"][1]["author_id"] = "A-01"
    cases.append(_expect_raises(
        "duplicate_author_id_raises", AuthorConsistencyError,
        lambda: parse_input(duplicate_author)))
    duplicate_name = _deep_copy(material)
    duplicate_name["authors"][1]["name"] = "Synth Author A"
    cases.append(_expect_raises(
        "duplicate_author_name_raises", AuthorConsistencyError,
        lambda: parse_input(duplicate_name)))
    broken_order = _deep_copy(material)
    broken_order["authors"][1]["order"] = 5
    cases.append(_expect_raises(
        "broken_author_order_raises", AuthorConsistencyError,
        lambda: parse_input(broken_order)))
    missing_title = _deep_copy(material)
    missing_title["submission"].pop("manuscript_title")
    cases.append(_expect_raises(
        "missing_title_raises", SubmissionSchemaError,
        lambda: parse_input(missing_title)))
    missing_venue = _deep_copy(material)
    missing_venue["submission"].pop("venue")
    cases.append(_expect_raises(
        "missing_venue_raises", SubmissionSchemaError,
        lambda: parse_input(missing_venue)))
    duplicate_material = _deep_copy(material)
    duplicate_material["materials"].append(
        {"name": "manuscript.md", "sha256": "c" * 64, "present": True})
    cases.append(_expect_raises(
        "duplicate_material_raises", SubmissionSchemaError,
        lambda: parse_input(duplicate_material)))
    duplicate_item = _deep_copy(material)
    duplicate_item["submission_items"].append(
        {"item_id": "manuscript_file", "status": "provided", "detail": "",
         "evidence": ""})
    cases.append(_expect_raises(
        "duplicate_item_raises", SubmissionSchemaError,
        lambda: parse_input(duplicate_item)))
    cases.append(_expect_raises(
        "bad_threshold_raises", AuthorConsistencyError,
        lambda: match_contributions(parsed_input["authors"],
                                    parsed_input["contributions"],
                                    threshold=1.5)))

    # ---- G. 时序核对分支 ----
    timeline_ok = check_timeline(record)
    cases.append(_case("timeline_status_ok", timeline_ok.status, STATUS_OK))
    cases.append(_case("timeline_submitted_after_finalized",
                       timeline_ok.submitted_after_finalized, True))
    cases.append(_case("timeline_receipt_after_submitted",
                       timeline_ok.receipt_after_submitted, True))
    cases.append(_case("timeline_gap_seconds", timeline_ok.gap_seconds, 55320))
    inverted = _deep_copy(material)
    inverted["submission"]["submitted_at"] = "2026-11-13T09:00:00+08:00"
    inverted_record = parse_input(inverted)["record"]
    inverted_timeline = check_timeline(inverted_record)
    cases.append(_case("timeline_inverted_status",
                       inverted_timeline.status, STATUS_INVALID))
    cases.append(_case("timeline_inverted_flag",
                       inverted_timeline.submitted_after_finalized, False))
    cases.append(_case("timeline_inverted_issue_count",
                       len(inverted_timeline.issues) >= 1, True))
    no_submit = _deep_copy(material)
    no_submit["submission"]["submitted_at"] = ""
    no_submit_record = parse_input(no_submit)["record"]
    no_submit_timeline = check_timeline(no_submit_record)
    cases.append(_case("timeline_missing_submit_status",
                       no_submit_timeline.status, STATUS_PENDING))
    cases.append(_case("timeline_missing_submit_gap",
                       no_submit_timeline.gap_seconds, 0))

    # ---- H. 稿件编号分支 ----
    number_ok = check_manuscript_number("JSE-2026-000417",
                                        ["JSE-2026-000412"])
    cases.append(_case("number_status_ok", number_ok.status, STATUS_OK))
    cases.append(_case("number_present", number_ok.present, True))
    cases.append(_case("number_charset_ok", number_ok.charset_ok, True))
    cases.append(_case("number_unique_ok", number_ok.unique_ok, True))
    number_missing = check_manuscript_number("", [])
    cases.append(_case("number_missing_status",
                       number_missing.status, STATUS_MISSING))
    cases.append(_case("number_missing_present", number_missing.present, False))
    number_dup = check_manuscript_number("JSE-2026-000412",
                                         ["JSE-2026-000412"])
    cases.append(_case("number_duplicate_status", number_dup.status,
                       STATUS_INVALID))
    cases.append(_case("number_duplicate_unique_ok",
                       number_dup.unique_ok, False))
    cases.append(_case("number_duplicate_of",
                       number_dup.duplicate_of, ["JSE-2026-000412"]))
    number_bad = check_manuscript_number("JSE 2026 #1", [])
    cases.append(_case("number_bad_charset", number_bad.charset_ok, False))
    cases.append(_case("number_bad_status", number_bad.status, STATUS_INVALID))

    # ---- I. 齐全性分支 ----
    complete_report = check_completeness(parsed_input["items"],
                                         parsed_input["materials"])
    cases.append(_case("completeness_status_complete",
                       complete_report.status, STATUS_COMPLETE))
    cases.append(_case("completeness_pending_empty",
                       complete_report.pending_ids, []))
    cases.append(_case("completeness_provided_count",
                       len(complete_report.provided_ids),
                       len(REQUIRED_SUBMISSION_ITEMS)))
    missing_item_material = _deep_copy(material)
    missing_item_material["submission_items"] = [
        item for item in missing_item_material["submission_items"]
        if item["item_id"] != "cover_letter"]
    missing_item_report = check_completeness(
        parse_input(missing_item_material)["items"],
        parse_input(missing_item_material)["materials"])
    cases.append(_case("completeness_missing_item_pending",
                       missing_item_report.pending_ids, ["cover_letter"]))
    cases.append(_case("completeness_missing_item_status",
                       missing_item_report.status, STATUS_PENDING))
    pending_material = _deep_copy(material)
    pending_material["submission_items"][0]["status"] = ITEM_STATUS_PENDING
    pending_report = check_completeness(
        parse_input(pending_material)["items"],
        parse_input(pending_material)["materials"])
    cases.append(_case("completeness_pending_branch",
                       pending_report.pending_ids, ["manuscript_file"]))
    unresolved_material = _deep_copy(material)
    unresolved_material["submission_items"][0]["evidence"] = "not_there.md"
    unresolved_report = check_completeness(
        parse_input(unresolved_material)["items"],
        parse_input(unresolved_material)["materials"])
    cases.append(_case("completeness_unresolved_evidence",
                       unresolved_report.evidence_unresolved,
                       ["manuscript_file"]))
    extra_material = _deep_copy(material)
    extra_material["submission_items"].append({
        "item_id": "preprint", "status": "provided", "detail": "extra",
        "evidence": ""})
    extra_report = check_completeness(
        parse_input(extra_material)["items"],
        parse_input(extra_material)["materials"])
    cases.append(_case("completeness_extra_item_listed",
                       extra_report.extra_ids, ["preprint"]))

    # ---- J. 上游交叉核对 ----
    cross = cross_check_upstream_materials(
        parsed_input["materials"], ["manuscript.md", "references.md",
                                    "supplements/SUP-A.md"])
    cases.append(_case("cross_matched_total", cross["matched_total"], 2))
    cases.append(_case("cross_missing_total", cross["missing_total"], 0))
    cases.append(_case("cross_all_matched", cross["all_matched"], True))
    cross_missing = cross_check_upstream_materials(
        parsed_input["materials"], ["manuscript.md"])
    cases.append(_case("cross_missing_detected",
                       cross_missing["missing_total"], 1))
    cases.append(_case("cross_missing_not_all", cross_missing["all_matched"],
                       False))

    # ---- K. 回执组装与整体状态 ----
    bundle = build_bundle(parsed_input, upstream={
        "step": 89, "available": True, "path": "089_formatting/outputs",
        "file_names": ["manuscript.md", "references.md"]},
        threshold=NAME_MATCH_THRESHOLD,
        generated_at="2026-11-15T10:00:00+00:00",
        mode="selftest", data_origin=DATA_ORIGIN_SELFTEST)
    cases.append(_case("bundle_overall_complete",
                       bundle.overall_state(), STATUS_COMPLETE))
    cases.append(_case("bundle_fingerprint_length",
                       len(bundle.fingerprint), 64))
    cases.append(_case("bundle_roundtrip_consistency",
                       ConsistencyReport.from_dict(
                           bundle.consistency.to_dict()).to_dict(),
                       bundle.consistency.to_dict()))
    pending_bundle_input = _deep_copy(material)
    pending_bundle_input["submission"]["manuscript_number"] = ""
    pending_bundle = build_bundle(parse_input(pending_bundle_input))
    cases.append(_case("bundle_pending_without_number",
                       pending_bundle.overall_state(), STATUS_PENDING))
    invalid_bundle_input = _deep_copy(material)
    invalid_bundle_input["submission"]["submitted_at"] = (
        "2026-11-13T09:00:00+08:00")
    invalid_bundle = build_bundle(parse_input(invalid_bundle_input))
    cases.append(_case("bundle_invalid_on_time_order",
                       invalid_bundle.overall_state(), STATUS_INVALID))
    inconsistent_bundle_input = _deep_copy(material)
    inconsistent_bundle_input["contribution_statement"]["entries"].pop()
    inconsistent_bundle = build_bundle(parse_input(inconsistent_bundle_input))
    cases.append(_case("bundle_invalid_on_author_mismatch",
                       inconsistent_bundle.overall_state(), STATUS_INVALID))
    cases.append(_case("bundle_human_gate_pending",
                       bundle.record.human_gate_state(), "awaiting_confirmation"))
    confirmed_input = _deep_copy(material)
    confirmed_input["human_confirmation"] = {
        "confirmed_by": "Synth Author A",
        "confirmed_at": "2026-11-15T09:50:00+08:00",
        "note": "confirmed in the venue system"}
    confirmed_record = parse_input(confirmed_input)["record"]
    cases.append(_case("human_gate_confirmed",
                       confirmed_record.human_gate_state(), "confirmed"))

    # ---- L. PDF 字节结构与 xref 偏移 ----
    lines = receipt_logical_lines(bundle, check_materials(bundle.materials),
                                  bundle.upstream.get("cross_check", {}))
    document = build_pdf_document(
        lines, title="Submission Receipt", author="Synth Author A",
        creation_date="2026-11-15T10:00:00+00:00")
    validation = validate_pdf_bytes(document.payload)
    cases.append(_case("pdf_header_ok", document.payload.startswith(b"%PDF-1.4"),
                       True))
    cases.append(_case("pdf_eof_ok",
                       document.payload.rstrip().endswith(b"%%EOF"), True))
    cases.append(_case("pdf_has_xref", b"\nxref\n" in document.payload, True))
    cases.append(_case("pdf_has_catalog",
                       b"/Type /Catalog" in document.payload, True))
    cases.append(_case("pdf_has_pages",
                       b"/Type /Pages" in document.payload, True))
    cases.append(_case("pdf_has_font",
                       b"/BaseFont /Helvetica" in document.payload, True))
    cases.append(_case("pdf_has_stream",
                       b"stream\n" in document.payload, True))
    cases.append(_case("pdf_has_offline_tag",
                       OFFLINE_TAG.encode("ascii") in document.payload, True))
    cases.append(_case("pdf_contains_manuscript_number",
                       b"JSE-2026-000417" in document.payload, True))
    cases.append(_case("pdf_ascii_only", validation["ascii_decodable"], True))
    cases.append(_case("pdf_validation_all_ok", validation["all_ok"], True))
    cases.append(_case("pdf_object_offsets_valid",
                       validation["object_offsets_valid"], True))
    cases.append(_case("pdf_startxref_valid",
                       validation["startxref_offset_valid"], True))
    cases.append(_case("pdf_size_matches", validation["size_matches"], True))
    cases.append(_case("pdf_length_consistent",
                       validation["length_fields_consistent"], True))
    cases.append(_case("pdf_page_count_matches_streams",
                       validation["page_count_matches_streams"], True))
    cases.append(_case("pdf_page_count_positive", document.page_count >= 1, True))
    parsed_offsets = pdf_object_offsets(document.payload)
    cases.append(_case("pdf_offsets_roundtrip",
                       parsed_offsets, document.object_offsets))
    cases.append(_case("pdf_offsets_point_at_objects",
                       all(document.payload[offset:offset + len(f"{oid} 0 obj")]
                           == f"{oid} 0 obj".encode("ascii")
                           for oid, offset in document.object_offsets.items()),
                       True))
    cases.append(_case("pdf_xref_offset_equals_startxref",
                       validation["startxref_value"], document.xref_offset))
    cases.append(_case("pdf_object_count_formula",
                       document.object_count, 5 + 2 * document.page_count))
    cases.append(_case("pdf_size_formula", document.size,
                       document.object_count + 1))
    cases.append(_case("pdf_document_roundtrip",
                       PDFDocument.from_dict(document.to_dict()).payload,
                       document.payload))
    cases.append(_case("pdf_layout_page_count",
                       pdf_layout_record(document, validation)["page_count"],
                       document.page_count))
    tampered = re.sub(rb"startxref\n(\d+)", rb"startxref\n1", document.payload,
                      count=1)
    cases.append(_case("pdf_validation_detects_bad_startxref",
                       validate_pdf_bytes(tampered)["startxref_offset_valid"],
                       False))
    broken = document.payload.replace(
        f"{document.object_offsets[1]:010d}".encode("ascii"),
        b"0000000123", 1)
    cases.append(_case("pdf_validation_detects_bad_offset",
                       validate_pdf_bytes(broken)["object_offsets_valid"], False))
    cases.append(_case("pdf_wrap_rejects_zero_width",
                       _expect_raises("pdf_wrap_zero", PDFBuildError,
                                      lambda: wrap_for_pdf("x", 0))["passed"],
                       True))
    cases.append(_case("pdf_paginate_rejects_zero",
                       _expect_raises("pdf_paginate_zero", PDFBuildError,
                                      lambda: paginate_lines(["x"], 0))["passed"],
                       True))
    cases.append(_case("pdf_build_rejects_empty_lines",
                       _expect_raises("pdf_build_empty", PDFBuildError,
                                      lambda: build_pdf_document(
                                          [], title="t", author="a"))["passed"],
                       True))
    cases.append(_case("pdf_escape_roundtrip",
                       pdf_escape("a(b)c\\d"), "a\\(b\\)c\\\\d"))
    cases.append(_case("ascii_transliterate_cjk",
                       ascii_transliterate("中"), "[U+4E2D]"))
    cases.append(_case("ascii_restore_roundtrip",
                       ascii_restore(ascii_transliterate("投稿回执中文")),
                       "投稿回执中文"))
    cases.append(_case("pdf_date_string_format",
                       pdf_date_string("2026-11-15T10:00:00+00:00"),
                       "D:20261115100000Z"))

    # ---- M. 产物渲染 ----
    material_summary = check_materials(bundle.materials)
    upstream_summary = bundle.upstream.get("cross_check", {})
    markdown = render_receipt_markdown(bundle, material_summary,
                                       upstream_summary, validation)
    cases.append(_case("markdown_has_offline_tag",
                       OFFLINE_TAG in markdown, True))
    cases.append(_case("markdown_has_number",
                       "JSE-2026-000417" in markdown, True))
    cases.append(_case("markdown_has_offline_statement",
                       OFFLINE_STATEMENT in markdown, True))
    rows = checklist_rows(bundle)
    cases.append(_case("checklist_row_count", len(rows),
                       len(REQUIRED_SUBMISSION_ITEMS)))
    cases.append(_case("checklist_first_row_id", rows[0]["item_id"],
                       REQUIRED_SUBMISSION_ITEMS[0]))
    author_rows = author_map_rows(bundle)
    cases.append(_case("author_map_row_count", len(author_rows),
                       len(bundle.authors)))
    cases.append(_case("author_map_first_order", author_rows[0]["author_order"],
                       1))
    payload = render_receipt_json(bundle, material_summary, upstream_summary,
                                   validation, bundle.overall_state())
    cases.append(_case("json_payload_has_state",
                       payload["overall_state"], STATUS_COMPLETE))
    cases.append(_case("json_payload_disclaimers",
                       len(payload["disclaimers"]) >= 4, True))
    cases.append(_case("json_payload_roundtrip_state",
                       ReceiptBundle.from_dict(payload).overall_state(),
                       STATUS_COMPLETE))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True, "actual": 1,
                             "expected": 1}])["passed"], 1))

    # ---- N. 时序与材料的补充分支 ----
    no_issued = _deep_copy(material)
    no_issued["submission"]["receipt_issued_at"] = ""
    no_issued_timeline = check_timeline(parse_input(no_issued)["record"])
    cases.append(_case("timeline_missing_receipt_status",
                       no_issued_timeline.status, STATUS_PENDING))
    cases.append(_case("timeline_missing_receipt_flag",
                       no_issued_timeline.receipt_after_submitted, False))
    bad_hash_material = _deep_copy(material)
    bad_hash_material["materials"][0]["sha256"] = "not-a-hash"
    bad_hash_summary = check_materials(
        parse_input(bad_hash_material)["materials"])
    cases.append(_case("materials_hash_invalid_detected",
                       bad_hash_summary["hash_format_invalid"], ["manuscript.md"]))
    cases.append(_case("materials_hash_all_valid",
                       bad_hash_summary["all_hashes_valid"], False))
    absent_material_summary = check_materials(
        parse_input(bad_hash_material)["materials"])
    cases.append(_case("materials_present_check_present",
                       absent_material_summary["all_present"], True))
    upstream_absent = build_bundle(parsed_input, upstream={
        "step": 89, "available": False, "path": "", "file_names": [],
        "reason": "上游 089 产物不存在（按可选输入处理，不推断其内容）"})
    cases.append(_case("bundle_without_upstream_available",
                       upstream_absent.upstream.get("available"), False))
    cases.append(_case("bundle_without_upstream_reason_kept",
                       bool(upstream_absent.upstream.get("reason")), True))
    cases.append(_case("bundle_without_upstream_cross_not_verifiable",
                       upstream_absent.upstream["cross_check"]["verifiable"],
                       False))
    cases.append(_case("bundle_without_upstream_cross_no_missing",
                       upstream_absent.upstream["cross_check"]["missing_total"],
                       0))
    cases.append(_case("bundle_without_upstream_cross_detail_kept",
                       bool(upstream_absent.upstream["cross_check"]["detail"]),
                       True))
    nested_cross = cross_check_upstream_materials(
        [MaterialItem(name="supplements/SUP-A.md", sha256="d" * 64,
                      present=True)],
        ["089_formatted/supplements/SUP-A.md"])
    cases.append(_case("cross_nested_suffix_match",
                       nested_cross["matched_total"], 1))
    unresolved_cross = cross_check_upstream_materials(
        [MaterialItem(name="supplements/SUP-Z.md", sha256="e" * 64,
                      present=True)],
        ["089_formatted/supplements/SUP-A.md"])
    cases.append(_case("cross_nested_suffix_mismatch",
                       unresolved_cross["missing_total"], 1))
    cases.append(_case("evidence_resolves_by_suffix",
                       _resolve_evidence("SUP-A.md",
                                         [MaterialItem(name="supplements/SUP-A.md",
                                                       sha256="f" * 64,
                                                       present=True)]), True))
    cases.append(_case("evidence_unresolved_returns_false",
                       _resolve_evidence("absent.md",
                                         [MaterialItem(name="manuscript.md",
                                                       sha256="0" * 64,
                                                       present=True)]), False))
    cases.append(_case("material_hash_format_ok",
                       MaterialItem(name="x.md", sha256="a" * 64,
                                    present=True).hash_format_ok(), True))
    cases.append(_case("material_hash_format_bad",
                       MaterialItem(name="x.md", sha256="zz",
                                    present=True).hash_format_ok(), False))
    cases.append(_case("item_pending_not_provided",
                       SubmissionItem(item_id="x",
                                      status=ITEM_STATUS_PENDING).is_provided(),
                       False))
    cases.append(_case("item_unknown_status_falls_back_to_pending",
                       SubmissionItem.from_dict(
                           {"item_id": "x", "status": "unknown"}).status,
                       ITEM_STATUS_PENDING))
    cases.append(_case("receipt_lines_contain_key_facts",
                       all(token in "\n".join(lines) for token in
                           ("JSE-2026-000417", OFFLINE_TAG,
                            "2026-11-15T09:42:00+08:00")), True))
    cases.append(_case("receipt_lines_carry_page_sections",
                       sum(1 for line in lines
                           if line.startswith(PDF_SECTION_MARKER)) >= 6, True))
    return cases


# ---------------------------------------------------------------------------
# 16. 步骤类
# ---------------------------------------------------------------------------


class Step090(Step):
    """090 submission：投稿记录的一致性核对与回执归档（人工闸门步骤）。"""

    SPEC_NUM = 90  # 与 steps_data.py 的 num=90 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把研究者在投稿系统中完成的提交转成可核对、可归档的回执记录："
        "按作者编号→姓名精确→姓名模糊三级匹配核对作者信息与贡献声明"
        "（出现、顺序、角色缺口、无主条目逐条给出差异），核对定稿≤投稿≤回执"
        "的时序并复算时间差，按非空/字符集/长度/含数字/不重复五项核对稿件"
        "编号，按固定清单核对必填提交项并把缺项如实记为 pending，"
        "输出合法 PDF 1.4 回执、中文全文、结构化 JSON 与明细清单。"
        "本步不联网、不代替作者投稿，也不编造稿件编号。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: ReceiptBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.document: PDFDocument | None = None
        self.pdf_validation: dict[str, Any] = {}
        self.material_summary: dict[str, Any] = {}
        self.upstream_cross: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    def run(self) -> StepResult:
        """装载 → 核对 → 归档 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_STEP])
        payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        threshold = float(self.ctx.config_value(
            NAME_MATCH_THRESHOLD_KEY, NAME_MATCH_THRESHOLD))
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_bundle(
            self.parsed,
            upstream=self.upstream,
            threshold=threshold,
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.material_summary = check_materials(self.bundle.materials)
        self.upstream_cross = _as_mapping(self.bundle.upstream.get("cross_check"))
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if bundle is None:
            raise PDFBuildError("回执结果未生成，拒绝写出空产物")
        store = self.store
        overall_state = bundle.overall_state()

        lines = receipt_logical_lines(bundle, self.material_summary,
                                      self.upstream_cross)
        self.document = build_pdf_document(
            lines,
            title=f"Submission receipt {bundle.record.manuscript_number}".strip(),
            author=bundle.record.submitter or "unrecorded submitter",
            creation_date=bundle.generated_at,
            line_width=int(self.ctx.config_value(
                "submission_pdf_line_width", PDF_LINE_WIDTH)),
            lines_per_page=int(self.ctx.config_value(
                "submission_pdf_lines_per_page", PDF_LINES_PER_PAGE)),
            font_size=int(self.ctx.config_value(
                "submission_pdf_font_size", PDF_FONT_SIZE)),
            leading=int(self.ctx.config_value(
                "submission_pdf_leading", PDF_LEADING)),
        )
        self.pdf_validation = validate_pdf_bytes(self.document.payload)
        if not self.pdf_validation["all_ok"]:
            failed = [key for key, value in self.pdf_validation.items()
                      if isinstance(value, bool) and not value]
            raise PDFValidationError(
                "PDF 字节级校验未通过：" + ", ".join(failed))

        written: list[_Path] = []
        written.append(store.write_bytes(ARTIFACT_MAIN, self.document.payload))
        markdown = render_receipt_markdown(
            bundle, self.material_summary, self.upstream_cross,
            self.pdf_validation)
        written.append(store.write_text(ARTIFACT_MD, markdown))
        payload = render_receipt_json(
            bundle, self.material_summary, self.upstream_cross,
            self.pdf_validation, overall_state)
        written.append(store.write_json(ARTIFACT_JSON, payload))
        written.append(store.write_csv(
            ARTIFACT_CHECKLIST_CSV, checklist_rows(bundle),
            ("item_id", "label", "status", "detail", "evidence",
             "evidence_resolved", "required")))
        written.append(store.write_csv(
            ARTIFACT_AUTHOR_CSV, author_map_rows(bundle),
            ("author_order", "author_id", "author_name", "match_status",
             "matched_entry_index", "matched_author_name", "similarity",
             "roles_declared", "roles_in_statement", "roles_missing",
             "name_in_statement_text", "email_present", "corresponding")))
        written.append(store.write_json(
            ARTIFACT_PDF_LAYOUT,
            pdf_layout_record(self.document, self.pdf_validation)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        self.recomputed = self._verify_from_disk()
        self.artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.artifact_records,
                                        self.recomputed, overall_state)))

        return self.ctx.result(
            artifacts=written,
            metrics={
                "overall_state": overall_state,
                "venue": bundle.record.venue,
                "manuscript_number": bundle.record.manuscript_number,
                "manuscript_number_status": bundle.number.status,
                "author_total": len(bundle.authors),
                "author_matched_total": sum(
                    1 for row in bundle.consistency.rows
                    if row.status in (CONSISTENT_MATCH, CONSISTENT_FUZZY)),
                "author_missing_total": len(bundle.consistency.missing_author_ids),
                "orphan_entry_total": len(bundle.consistency.orphan_entry_indexes),
                "order_consistent": bundle.consistency.order_consistent,
                "contribution_consistent": bundle.consistency.consistent,
                "timeline_status": bundle.timeline.status,
                "submitted_at": bundle.record.submitted_at,
                "timeline_gap_seconds": bundle.timeline.gap_seconds,
                "required_item_total": len(bundle.completeness.required_ids),
                "required_item_provided": len(bundle.completeness.provided_ids),
                "required_item_pending": len(bundle.completeness.pending_ids),
                "material_total": len(bundle.materials),
                "material_hashes_valid": self.material_summary.get(
                    "all_hashes_valid", False),
                "upstream_available": bool(self.upstream.get("available")),
                "upstream_matched_total": self.upstream_cross.get(
                    "matched_total", 0),
                "upstream_missing_total": self.upstream_cross.get(
                    "missing_total", 0),
                "pdf_byte_length": self.document.byte_length,
                "pdf_page_count": self.document.page_count,
                "pdf_validation_ok": bool(self.pdf_validation.get("all_ok")),
                "offline_submission": True,
                "requires_human_confirmation": True,
                "human_gate_state": bundle.record.human_gate_state(),
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle.fingerprint,
            },
            note=("回执只归档研究者录入的投稿记录：没有联网、没有代替作者提交、"
                  "没有编造稿件编号；作者—贡献一致性、提交时序、稿件编号与"
                  "必填提交项逐项核对并留痕，缺项如实记为 pending。"
                  "最终投稿事实与人工放行由作者本人确认。"),
        )

    # ---------- 产物读回与复算 ----------
    def _read_text(self, name: str) -> str:
        try:
            return self.store.read_text(name)
        except (FileNotFoundError, OSError, UnicodeDecodeError):
            return ""

    def _read_json(self, name: str) -> dict[str, Any]:
        try:
            data = io.read_json(self.store.resolve(name))
        except (FileNotFoundError, OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘读回产物并重算关键量（不信任内存中的判断）。"""
        report: dict[str, Any] = {"checks": [], "consistent": False}
        bundle = self.bundle
        if bundle is None:
            return report
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        try:
            pdf_bytes = self.store.resolve(ARTIFACT_MAIN).read_bytes()
        except (FileNotFoundError, OSError):
            pdf_bytes = b""
        pdf_checks = validate_pdf_bytes(pdf_bytes)
        report["checks"].append({
            "name": "json_readable",
            "ok": bool(payload),
            "detail": f"读回 {ARTIFACT_JSON}",
        })
        recomputed_consistency = match_contributions(
            bundle.authors, bundle.contributions,
            statement_text=bundle.contribution_text,
            threshold=NAME_MATCH_THRESHOLD)
        stored_consistency = _as_mapping(payload.get("consistency"))
        stored_missing = _as_text_list(
            stored_consistency.get("missing_author_ids"))
        stored_orphans = [_as_int(item, -1) for item
                          in _as_sequence(stored_consistency.get(
                              "orphan_entry_indexes"))]
        report["checks"].append({
            "name": "consistency_recomputed_matches",
            "ok": (recomputed_consistency.missing_author_ids == stored_missing
                   and recomputed_consistency.orphan_entry_indexes
                   == stored_orphans
                   and recomputed_consistency.order_consistent
                   == _as_bool(stored_consistency.get("order_consistent"))),
            "detail": "从产物读回的作者—贡献核对结论与重新计算一致",
        })
        recomputed_number = check_manuscript_number(
            bundle.record.manuscript_number, bundle.record.prior_numbers)
        report["checks"].append({
            "name": "number_recomputed_matches",
            "ok": recomputed_number.to_dict()
            == _as_mapping(payload.get("manuscript_number_check")),
            "detail": "稿件编号核对结论重新计算一致",
        })
        recomputed_timeline = check_timeline(bundle.record)
        report["checks"].append({
            "name": "timeline_recomputed_matches",
            "ok": recomputed_timeline.to_dict()
            == _as_mapping(payload.get("timeline")),
            "detail": "提交时序核对结论重新计算一致",
        })
        report["checks"].append({
            "name": "pdf_bytes_valid_on_disk",
            "ok": bool(pdf_checks.get("all_ok")),
            "detail": f"磁盘上的 PDF 字节结构校验 all_ok="
                      f"{pdf_checks.get('all_ok')}",
        })
        report["checks"].append({
            "name": "markdown_carries_offline_notice",
            "ok": OFFLINE_TAG in markdown and OFFLINE_STATEMENT in markdown,
            "detail": "中文全文含离线声明标记与说明",
        })
        try:
            checklist = io.read_csv(self.store.resolve(ARTIFACT_CHECKLIST_CSV))
        except (FileNotFoundError, OSError, ValueError):
            checklist = []
        report["checks"].append({
            "name": "checklist_row_count_matches",
            "ok": len(checklist) == len(bundle.completeness.required_ids),
            "detail": f"清单 {len(checklist)} 行 / 必填项 "
                      f"{len(bundle.completeness.required_ids)} 项",
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["pdf_validation"] = pdf_checks
        report["overall_state"] = bundle.overall_state()
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check(name="bundle_built", passed=False,
                          detail="回执结果未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        consistency = _as_mapping(payload.get("consistency"))
        timeline = _as_mapping(payload.get("timeline"))
        number = _as_mapping(payload.get("manuscript_number_check"))
        completeness = _as_mapping(payload.get("completeness"))
        checks: list[Check] = []

        # 1. 主产物存在且是真正的 PDF 字节
        main_path = self.store.resolve(ARTIFACT_MAIN)
        pdf_bytes = b""
        if main_path.is_file():
            pdf_bytes = main_path.read_bytes()
        pdf_checks = validate_pdf_bytes(pdf_bytes)
        head_tail_ok = (pdf_bytes.startswith(b"%PDF-1.4")
                        and pdf_bytes.rstrip(b"\r\n \t").endswith(b"%%EOF"))
        checks.append(Check(
            name="receipt_pdf_exists_and_is_pdf",
            passed=(main_path.is_file() and head_tail_ok),
            detail=(f"主产物 {ARTIFACT_MAIN} 字节 {len(pdf_bytes)}，"
                    f"PDF 头尾合法={head_tail_ok}"),
            evidence=ARTIFACT_MAIN))

        # 2. PDF 的 xref 偏移与对象实际字节位置一致（独立复算）
        offsets = pdf_object_offsets(pdf_bytes)
        offsets_ok = bool(offsets)
        for oid, offset in offsets.items():
            marker = f"{oid} 0 obj".encode("ascii")
            if not (0 <= offset < len(pdf_bytes)
                    and pdf_bytes[offset:offset + len(marker)] == marker):
                offsets_ok = False
                break
        checks.append(Check(
            name="pdf_xref_offsets_point_to_objects",
            passed=offsets_ok and pdf_checks.get("object_offsets_valid") is True,
            detail=(f"从 PDF 字节解析出 {len(offsets)} 个对象偏移，"
                    f"逐个指向对应 'N 0 obj'={offsets_ok}"),
            evidence=ARTIFACT_MAIN))

        # 3. PDF 结构性校验全过（页数、长度、Size）
        checks.append(Check(
            name="pdf_structure_validated",
            passed=bool(pdf_checks.get("all_ok")),
            detail=(f"字节级校验 all_ok={pdf_checks.get('all_ok')}，"
                    f"页数声明 {pdf_checks.get('page_count_declared')}，"
                    f"内容流 {pdf_checks.get('stream_count')} 个"),
            evidence=ARTIFACT_MAIN))

        # 4. PDF 页数与产物记录一致
        layout = self._read_json(ARTIFACT_PDF_LAYOUT)
        checks.append(Check(
            name="pdf_page_count_consistent",
            passed=(_as_int(layout.get("page_count"), -1)
                    == _as_int(pdf_checks.get("page_count_declared"), -2)
                    == _as_int(pdf_checks.get("stream_count"), -3)
                    and _as_int(layout.get("page_count"), -1) >= 1),
            detail=(f"布局记录页数 {layout.get('page_count')}，"
                    f"PDF 内声明 {pdf_checks.get('page_count_declared')}，"
                    f"内容流 {pdf_checks.get('stream_count')} 个"),
            evidence=ARTIFACT_PDF_LAYOUT))

        # 5. 中文全文伴随文件存在且含离线声明
        checks.append(Check(
            name="companion_markdown_with_offline_notice",
            passed=(bool(markdown) and OFFLINE_TAG in markdown
                    and OFFLINE_STATEMENT in markdown),
            detail=(f"同名 .md {len(markdown)} 字符，"
                    f"含离线声明={OFFLINE_TAG in markdown}"),
            evidence=ARTIFACT_MD))

        # 6. 结构化回执可读且含关键区块
        required_blocks = ("record", "authors", "consistency", "timeline",
                           "manuscript_number_check", "completeness",
                           "materials", "upstream", "disclaimers")
        missing_blocks = [block for block in required_blocks
                          if block not in payload]
        checks.append(Check(
            name="structured_receipt_complete",
            passed=(not missing_blocks and bool(payload.get("fingerprint"))),
            detail=(f"结构化回执区块 {len(required_blocks) - len(missing_blocks)}"
                    f"/{len(required_blocks)} 齐备，缺失 {missing_blocks}"),
            evidence=ARTIFACT_JSON))

        # 7. 作者—贡献一致性：从产物读回的结论与重新计算一致
        recomputed_consistency = match_contributions(
            bundle.authors, bundle.contributions,
            statement_text=bundle.contribution_text,
            threshold=NAME_MATCH_THRESHOLD)
        stored_missing = _as_text_list(consistency.get("missing_author_ids"))
        stored_orphans = [int(item) for item
                           in _as_sequence(consistency.get("orphan_entry_indexes"))]
        checks.append(Check(
            name="author_contribution_consistency_recomputed",
            passed=(recomputed_consistency.missing_author_ids == stored_missing
                    and recomputed_consistency.orphan_entry_indexes
                    == stored_orphans
                    and recomputed_consistency.order_consistent
                    == _as_bool(consistency.get("order_consistent"))),
            detail=(f"未匹配作者 {len(stored_missing)} 位、"
                    f"无主条目 {len(stored_orphans)} 条、"
                    f"顺序一致={consistency.get('order_consistent')}，"
                    f"重新计算一致"),
            evidence=ARTIFACT_JSON))

        # 8. 每位作者都在贡献声明中出现（逐条复算）
        rows = [_as_mapping(item) for item
                in _as_sequence(consistency.get("rows"))]
        rows_ok = bool(rows) and all(
            _as_bool(row.get("name_in_statement_text")) for row in rows)
        absent_names = _as_text_list(consistency.get("authors_absent_from_text"))
        checks.append(Check(
            name="every_author_appears_in_contribution_statement",
            passed=rows_ok and not absent_names,
            detail=(f"作者 {len(rows)} 位，全部出现在贡献声明正文="
                    f"{rows_ok}，未出现者 {absent_names}"),
            evidence=ARTIFACT_JSON))

        # 9. 署名顺序与贡献声明出现顺序一致
        checks.append(Check(
            name="author_order_matches_statement_order",
            passed=_as_bool(consistency.get("order_consistent")),
            detail=(f"贡献声明中出现的作者顺序 "
                    f"{_as_text_list(consistency.get('order_observed'))}，"
                    f"与署名顺序一致="
                    f"{consistency.get('order_consistent')}"),
            evidence=ARTIFACT_JSON))

        # 10. 提交时间被记录且时序合法（不早于材料定稿时间）
        submitted_at = bundle.record.submitted_at
        stored_timeline = timeline
        recomputed_timeline = check_timeline(bundle.record)
        stored_issues = _as_text_list(stored_timeline.get("issues"))
        ordering_ok = _as_bool(stored_timeline.get("submitted_after_finalized"))
        ordering_pending = (_as_text(stored_timeline.get("status")) == STATUS_PENDING
                            and any("定稿时间" in issue for issue in stored_issues))
        checks.append(Check(
            name="submission_time_recorded_and_ordered",
            passed=(bool(submitted_at)
                    and submitted_at == _as_text(stored_timeline.get("submitted_at"))
                    and (ordering_ok or ordering_pending)
                    and _as_text(stored_timeline.get("status")) != STATUS_INVALID
                    and recomputed_timeline.gap_seconds
                    == _as_int(stored_timeline.get("gap_seconds"), -1)),
            detail=(f"投稿时间 {submitted_at or '未记录'}，"
                    f"时序状态 {stored_timeline.get('status')}，"
                    f"定稿到投稿 {stored_timeline.get('gap_seconds')} 秒，"
                    f"回执签发 {bundle.record.receipt_issued_at or '未记录'}"),
            evidence=ARTIFACT_JSON))

        # 11. 稿件编号非空、格式合规且不与历史编号重复
        recomputed_number = check_manuscript_number(
            bundle.record.manuscript_number, bundle.record.prior_numbers)
        checks.append(Check(
            name="manuscript_number_valid_and_unique",
            passed=(recomputed_number.to_dict() == number
                    and _as_text(number.get("status")) == STATUS_OK
                    and _as_bool(number.get("present"))
                    and _as_bool(number.get("unique_ok"))),
            detail=(f"稿件编号 {number.get('value') or '未记录'}，"
                    f"字符集={number.get('charset_ok')}，"
                    f"唯一={number.get('unique_ok')}"),
            evidence=ARTIFACT_JSON))

        # 12. 必填提交项齐全性核对已执行且结论可复算
        recomputed_completeness = check_completeness(bundle.items,
                                                     bundle.materials)
        stored_pending = _as_text_list(completeness.get("pending_ids"))
        checks.append(Check(
            name="required_items_completeness_recomputed",
            passed=(recomputed_completeness.pending_ids == stored_pending
                    and recomputed_completeness.status
                    == _as_text(completeness.get("status"))
                    and len(_as_text_list(completeness.get("required_ids")))
                    == len(REQUIRED_SUBMISSION_ITEMS)),
            detail=(f"必填项 {len(REQUIRED_SUBMISSION_ITEMS)} 项，"
                    f"已提供 {len(_as_text_list(completeness.get('provided_ids')))}，"
                    f"待补 {stored_pending}"),
            evidence=ARTIFACT_CHECKLIST_CSV))

        # 13. 清单 CSV 行数与必填项数一致
        try:
            checklist = io.read_csv(self.store.resolve(ARTIFACT_CHECKLIST_CSV))
        except (FileNotFoundError, OSError, ValueError):
            checklist = []
        required_ids = [row.get("item_id") for row in checklist
                        if _as_text(row.get("required")) == "1"]
        checks.append(Check(
            name="checklist_csv_matches_required_items",
            passed=(len(checklist) >= len(REQUIRED_SUBMISSION_ITEMS)
                    and required_ids == list(REQUIRED_SUBMISSION_ITEMS)),
            detail=(f"清单 CSV {len(checklist)} 行，其中必填 "
                    f"{len(required_ids)} 项与固定清单一致"),
            evidence=ARTIFACT_CHECKLIST_CSV))

        # 14. 作者映射 CSV 行数与作者数一致
        try:
            author_rows = io.read_csv(self.store.resolve(ARTIFACT_AUTHOR_CSV))
        except (FileNotFoundError, OSError, ValueError):
            author_rows = []
        checks.append(Check(
            name="author_map_csv_matches_author_count",
            passed=(len(author_rows) == len(bundle.authors)
                    and len(author_rows) >= 1),
            detail=(f"作者映射 CSV {len(author_rows)} 行 / 作者 "
                    f"{len(bundle.authors)} 位"),
            evidence=ARTIFACT_AUTHOR_CSV))

        # 15. 回执明确声明未联网投稿（PDF 与全文同时含标记）
        checks.append(Check(
            name="offline_submission_declared",
            passed=(OFFLINE_TAG.encode("ascii") in pdf_bytes
                    and OFFLINE_TAG in markdown
                    and _as_text_list(payload.get("disclaimers")) != []),
            detail=("PDF 字节与中文全文均含离线声明标记，"
                    "结构化回执含声明条目"),
            evidence=ARTIFACT_JSON))

        # 16. 人工闸门状态如实记录
        gate_state = bundle.record.human_gate_state()
        stored_gate = _as_text(payload.get("human_gate_state"))
        checks.append(Check(
            name="human_gate_state_recorded",
            passed=(gate_state in {"confirmed", "awaiting_confirmation"}
                    and stored_gate == gate_state),
            detail=(f"人工闸门状态 {gate_state}；"
                    f"确认人 {bundle.record.human_confirmed_by or '未记录'}；"
                    f"产物记录值 {stored_gate or '未记录'}"),
            evidence=ARTIFACT_JSON))

        # 17. 上游 089 的可用性被如实记录
        upstream_available = bool(self.upstream.get("available"))
        upstream_reason = _as_text(self.upstream.get("reason"))
        stored_upstream = _as_mapping(payload.get("upstream"))
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=(upstream_available
                    == _as_bool(stored_upstream.get("available"))
                    and (upstream_available or bool(upstream_reason))),
            detail=(f"上游 089 可用={upstream_available}，"
                    f"不可用原因已记录={bool(upstream_reason) or upstream_available}"),
            evidence=ARTIFACT_JSON))

        # 18. 核验记录与内嵌自测已写出
        verification = self._read_json(ARTIFACT_VERIFICATION)
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="verification_and_selftest_records_written",
            passed=(_as_int(selftest.get("total"), 0)
                    >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)
                    and _as_int(verification.get("artifact_count"), 0) >= 4),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过，"
                    f"核验记录登记 {_as_int(verification.get('artifact_count'), 0)} "
                    "个产物"),
            evidence=ARTIFACT_SELFTEST))

        # 19. 总体状态与四个分项结论自洽（不是硬编码状态）
        stored_state = _as_text(payload.get("overall_state"))
        expected_state = STATUS_COMPLETE
        if not (_as_bool(consistency.get("consistent"))
                and _as_text(timeline.get("status")) == STATUS_OK
                and _as_text(number.get("status")) == STATUS_OK
                and _as_text(completeness.get("status")) == STATUS_COMPLETE):
            expected_state = STATUS_PENDING
        if (_as_text(timeline.get("status")) == STATUS_INVALID
                or _as_text(number.get("status")) == STATUS_INVALID
                or not _as_bool(consistency.get("consistent"))):
            expected_state = STATUS_INVALID
        checks.append(Check(
            name="overall_state_consistent_with_components",
            passed=stored_state == expected_state,
            detail=(f"产物记录的总体状态 {stored_state}；"
                    f"由四项分项结论推出的状态 {expected_state}"),
            evidence=ARTIFACT_JSON))

        # 20. 声明 complete 时不得残留任何 pending 项
        pending_ids = _as_text_list(completeness.get("pending_ids"))
        claims_complete = (stored_state == STATUS_COMPLETE
                           and _as_text(completeness.get("status"))
                           == STATUS_COMPLETE)
        checks.append(Check(
            name="complete_state_has_no_pending_items",
            passed=(not claims_complete or not pending_ids),
            detail=(f"声明 complete 时待补项数 {len(pending_ids)}；"
                    f"待补清单 {pending_ids}"),
            evidence=ARTIFACT_CHECKLIST_CSV))

        # 21. 随稿材料的登记信息合规（哈希格式、提交状态）
        material_rows = [_as_mapping(item) for item
                         in _as_sequence(payload.get("materials"))]
        bad_hashes = [row.get("name") for row in material_rows
                      if not SHA256_HEX_RE.match(_as_text(row.get("sha256")))]
        absent_materials = [row.get("name") for row in material_rows
                            if not _as_bool(row.get("present"))]
        recomputed_materials = check_materials(bundle.materials)
        checks.append(Check(
            name="material_manifest_hashes_wellformed",
            passed=(bool(material_rows)
                    and not bad_hashes
                    and recomputed_materials.get("all_hashes_valid") is True
                    and recomputed_materials.get("all_present") is True),
            detail=(f"随稿材料 {len(material_rows)} 份，"
                    f"哈希格式不合规 {bad_hashes}，"
                    f"未标记已提交 {absent_materials}"),
            evidence=ARTIFACT_JSON))

        # 22. 与上游 089 材料包的文件名对照结果与磁盘事实一致
        stored_cross = _as_mapping(
            _as_mapping(payload.get("upstream_cross_check")))
        upstream_available = bool(self.upstream.get("available"))
        cross_ok = (_as_bool(stored_cross.get("verifiable"))
                    == upstream_available
                    and _as_int(stored_cross.get("matched_total"), -1)
                    + _as_int(stored_cross.get("missing_total"), -1)
                    == len(bundle.materials))
        checks.append(Check(
            name="upstream_material_crosscheck_consistent",
            passed=cross_ok,
            detail=(f"上游可用={upstream_available}，"
                    f"对照可执行={stored_cross.get('verifiable')}，"
                    f"对上 {stored_cross.get('matched_total')} / "
                    f"未对上 {stored_cross.get('missing_total')}，"
                    f"材料共 {len(bundle.materials)} 份"),
            evidence=ARTIFACT_JSON))

        # 23. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))
        return checks


# ---------------------------------------------------------------------------
# 17. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 090 submission：投稿回执归档与一致性核对")
    parser.add_argument("--self-test", action="store_true",
                        help="运行内嵌确定性自测")
    parser.add_argument("--selftest", action="store_true",
                        help="以合成自检输入执行整步")
    parser.add_argument("--list-tests", action="store_true",
                        help="列出全部自测用例名")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.list_tests:
        for case in self_test():
            print(f"{'PASS' if case['passed'] else 'FAIL'}  {case['name']}")
        return 0
    if args.self_test:
        cases = self_test()
        failed = [case for case in cases if not case["passed"]]
        for case in failed:
            print(f"FAIL {case['name']}: actual={case['actual']!r} "
                  f"expected={case['expected']!r}")
        print(f"自测 {len(cases) - len(failed)}/{len(cases)} 通过")
        return 0 if not failed else 1
    if args.selftest:
        from research_agent.core import context_for
        result = STEP_CLASS(context_for(STEP_NUM, mode="selftest")).execute()
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


STEP_CLASS = Step090


if __name__ == "__main__":
    _sys.exit(main())
