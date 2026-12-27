# -*- coding: utf-8 -*-
"""步骤 096/100 · resubmission：提交返修稿，等待最终决定。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=96 记录，本模块不另写一套）：
    职责  : 提交返修稿，等待最终决定
    输入  : 095（回复信终稿）
    输出  : 返修提交回执
    产物  : outputs/096_resubmission.pdf（合法 PDF 1.4）
    验收  : 修订版与回复信一一对应；提交记录存档
    关联  : 无（rk 为空，属流程管理步）

本模块把「研究者已经在期刊系统提交返修稿、等待最终决定」这一事实，转成
**可复算、可核对、可归档**的记录工作。核心计算链：

    1. **材料装载与结构化**（``load_input`` / ``parse_*``）：把录入的返修材料
       解析为 12 类数据模型（返修章节、修订条目、回复信条目、承诺条目、
       提交记录、历史提交、文件清单、核对表行、覆盖结论、存档核对、清单核对、
       回执总装）。字段缺失、编号重复、结构非法一律抛错，不静默兜底造假数据。
    2. **修改位置定位**（``locate_revision_anchor``）：回复信每条回应声称的
       修改位置必须能在返修稿中定位。按「章节编号 → 章节标题 → 修订锚点 →
       稿件正文子串」四级判定，逐级给出可复核的匹配依据；四级皆不成立即判
       「声称的位置在返修稿中不存在」。
    3. **一一对应与反向覆盖**（``build_correspondence``）：正向要求每条回应
       至少定位到一处修订并覆盖至少一条修订条目；反向要求每条实质修订条目
       都被至少一条回应覆盖，**反向差集必须为空**。二者共同构成验收口径里的
       「修订版与回复信一一对应」。
    4. **最大匹配复算**（``max_bipartite_matching``）：用增广路算法求出回应与
       修订之间的最大二部匹配，匹配规模是「对应」这一验收项的量化证据。
    5. **提交记录存档核对**（``check_submission_archive``）：版本号相对历史
       提交单调递增、稿件编号在全部提交记录中唯一、提交时间不早于回复信终稿
       与返修稿定稿时间；同时用哈希链（``build_archive_ledger``）把提交记录
       串成可复算的存档台账。
    6. **文件清单独立复算**（``check_file_manifest``）：清单中每份文件的
       SHA-256 由程序按录入正文重新计算并与登记值逐字节比对，字节数同样复算；
       清单内容与返修稿、回复信的锚点互相印证。
    7. **回执归档**（``pdf_build_document`` / ``render_receipt_markdown``）：
       产出合法 PDF 1.4（纯标准库装配 Catalog/Pages/Page/Contents/Font 对象，
       按写入前字节长度精确计算 xref 偏移，附 trailer / startxref / %%EOF）、
       同名中文全文 .md、结构化 .json、对应核对表 .csv、存档台账 .jsonl、
       清单复算表 .csv 与核验记录。

程序不做、也绝不伪装做的事：
    * 不替人提交、不联网：运行环境无网络，本模块不访问任何期刊投稿系统，
      只处理研究者已经录入的提交记录与回执字段；产物中明确声明未联网提交。
    * 不伪造提交：没有真实提交记录时相关字段一律记为 pending，不编造稿件
      编号、提交时间、版本号或决定日期。
    * 不替期刊或审稿人做最终决定：最终决定属于期刊流程，程序只等待、只登记。
    * 不把本地一致性核对说成「期刊已受理」：本地核对只证明录入材料内部自洽。
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 声明。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 096_resubmission/s096_resubmission.py --self-test
    python 096_resubmission/s096_resubmission.py --selftest
    python -m research_agent run 096 --selftest
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path as _Path
from typing import Any, Callable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（096_resubmission/），不是 Python 包。
# 加入项目根，使本文件独立运行 `--self-test` 时仍能导入 research_agent 框架。
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import (
    Check,
    EvidenceError as MissingInputError,
    PLACEHOLDER_RE,
    Step,
    StepResult,
)
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、受控枚举、机器标记与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 96
SLUG = "resubmission"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源（PDF 产物）。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel          # 096_resubmission.pdf
ARTIFACT_MD = "096_resubmission.md"                     # 同名中文全文
ARTIFACT_JSON = "096_resubmission.json"                 # 结构化回执
ARTIFACT_CORRESPONDENCE_CSV = "096_correspondence.csv"  # 修订—回复对应核对表
ARTIFACT_ARCHIVE_CSV = "096_submission_archive.csv"     # 提交记录存档表
ARTIFACT_LEDGER = "096_archive_ledger.jsonl"            # 提交记录哈希链台账
ARTIFACT_MANIFEST_CSV = "096_file_manifest.csv"         # 文件清单复算表
ARTIFACT_PDF_LAYOUT = "096_pdf_layout.json"             # PDF 对象布局与偏移
ARTIFACT_SELFTEST = "096_self_test.json"                # 内嵌自测记录
ARTIFACT_VERIFICATION = "096_verification.json"          # 核验记录

INPUT_NAME = "096_input"
UPSTREAM_STEP = 95

# 提交记录中必须登记的文件（缺项如实记为 pending，不伪造为已提交）。
REQUIRED_DOCUMENT_NAMES: tuple[str, ...] = (
    "manuscript_revised.md",
    "response_letter_final.md",
)

# 承诺条目的受控状态。
COMMITMENT_PROMISED = "promised"
COMMITMENT_FULFILLED = "fulfilled"
COMMITMENT_PENDING = "pending"
ALLOWED_COMMITMENT_STATUS: tuple[str, ...] = (
    COMMITMENT_PROMISED,
    COMMITMENT_FULFILLED,
    COMMITMENT_PENDING,
)
COMMITMENT_STATUS_LABELS: dict[str, str] = {
    COMMITMENT_PROMISED: "已承诺（尚未在返修稿中兑现）",
    COMMITMENT_FULFILLED: "已兑现（可在返修稿中定位）",
    COMMITMENT_PENDING: "待定（研究者尚未登记状态）",
}

# 提交记录状态。
SUBMISSION_SUBMITTED = "submitted"
SUBMISSION_PENDING = "pending"
ALLOWED_SUBMISSION_STATUS: tuple[str, ...] = (
    SUBMISSION_SUBMITTED,
    SUBMISSION_PENDING,
)

# 核对结论状态。
STATUS_OK = "ok"
STATUS_COMPLETE = "complete"
STATUS_PENDING = "pending"
STATUS_INVALID = "invalid"
STATUS_MISSING = "missing"

# 修改位置定位的判定结果。
LOCATE_SECTION_ID = "matched_section_id"
LOCATE_SECTION_TITLE = "matched_section_title"
LOCATE_CHANGE_ANCHOR = "matched_change_anchor"
LOCATE_MANUSCRIPT_TEXT = "matched_manuscript_text"
LOCATE_UNMATCHED = "unmatched"
LOCATE_EMPTY = "empty_location"

LOCATE_LABELS: dict[str, str] = {
    LOCATE_SECTION_ID: "命中章节编号",
    LOCATE_SECTION_TITLE: "命中章节标题",
    LOCATE_CHANGE_ANCHOR: "命中修订锚点",
    LOCATE_MANUSCRIPT_TEXT: "命中稿件正文子串",
    LOCATE_UNMATCHED: "未在返修稿中定位到",
    LOCATE_EMPTY: "修改位置为空",
}

# 时间戳解析支持的形态。
TIMESTAMP_RE = re.compile(
    r"^(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})"
    r"(?:[T ](?P<hh>\d{2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?)?"
    r"\s*(?P<tz>Z|[+-]\d{2}:?\d{2})?$"
)
VERSION_RE = re.compile(r"^[vV]?(\d{1,6})$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
MANUSCRIPT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{3,39}$")
WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")
UNICODE_TAG_RE = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
COMMENT_ID_RE = re.compile(r"\b[A-Z]{1,4}-\d{2,4}\b")

# 章节标题归一化时剔除的标点（用于「章节编号 → 章节标题」两级定位）。
TITLE_PUNCT_RE = re.compile(r"[\s:：.。,，;；、·•\-—–_/\\()（）\[\]【】]+")

# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）。
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 10
PDF_TITLE_FONT_SIZE = 13
PDF_SECTION_FONT_SIZE = 11
PDF_LEADING = 14
PDF_MARGIN_LEFT = 54
PDF_TOP_Y = 744
PDF_LINE_WIDTH = 94
PDF_LINES_PER_PAGE = 48
PDF_PRODUCER = "research_agent stdlib pdf14 (step096 resubmission)"

# PDF 固定对象体（全部 ASCII，便于字节级偏移复算）。
PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% step096 resubmission receipt; stdlib-pdf-1.4; "
               b"ascii-transliterated content; full text in companion .md\n")
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_FONT_BOLD_BODY = (b"<< /Type /Font /Subtype /Type1 "
                      b"/BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

# PDF 内容流里的行首标记：'# ' 为主标题，'## ' 为小节标题。
PDF_TITLE_MARKER = "# "
PDF_SECTION_MARKER = "## "

# 自检材料声明。
SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"
DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

# 产物中必须出现的机器可检索标记（ASCII，便于在 PDF 字节中直接检索）。
OFFLINE_TAG = ("OFFLINE-RESUBMISSION: NO ONLINE SUBMISSION WAS PERFORMED "
               "BY THIS PROGRAM")
OFFLINE_STATEMENT = (
    "本程序未联网提交返修稿：仅在本地核对修订稿与回复信的对应关系、"
    "登记并归档提交记录，没有访问任何期刊投稿系统，也没有代替作者完成"
    "任何提交动作。"
)
ARCHIVE_STATEMENT = (
    "本回执由步骤 096 在本地生成，用于归档返修提交记录；"
    "它证明录入材料内部自洽，不等于期刊已受理返修稿，"
    "也不代表编辑或审稿人已作出最终决定。"
)
CORRESPONDENCE_TAG = ("ONE-TO-ONE: EVERY RESPONSE ENTRY MUST LOCATE ITS "
                       "CHANGE LOCATION IN THE REVISED MANUSCRIPT")
COVERAGE_TAG = ("REVERSE-COVERAGE: EVERY SUBSTANTIVE CHANGE MUST BE "
                 "EXPLAINED BY AT LEAST ONE RESPONSE ENTRY")
ARCHIVE_TAG = ("ARCHIVE: VERSION MUST BE MONOTONIC, MANUSCRIPT NUMBER "
               "UNIQUE, SUBMISSION TIME NOT EARLIER THAN THE FINAL LETTER")
MANIFEST_TAG = ("MANIFEST: EVERY LISTED FILE CARRIES A SHA-256 THAT THE "
                "PROGRAM RECOMPUTES INDEPENDENTLY")
PENDING_STATEMENT = (
    "没有真实提交记录时，相关字段一律记为 pending：程序不代填提交时间、"
    "稿件编号、版本号或决定日期。"
)

# 人工闸门状态。
HUMAN_CONFIRMED = "confirmed"
HUMAN_AWAITING = "awaiting_confirmation"

# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」「程序侧错误」
# ---------------------------------------------------------------------------


class ResubmissionSchemaError(ValueError):
    """返修材料的字段、类型或结构不符合 schema。"""


class ResponseLetterError(ValueError):
    """回复信条目结构非法（编号重复、必填字段缺失等）。"""


class ManuscriptStructureError(ValueError):
    """返修稿章节或修订条目结构自相矛盾。"""


class ArchiveRecordError(ValueError):
    """提交记录结构非法（版本无法解析、编号缺失等）。"""


class ManifestConsistencyError(ValueError):
    """文件清单结构非法（重名、缺内容等）。"""


class PDFBuildError(ValueError):
    """PDF 对象装配或内容流构造失败（程序侧问题）。"""


class PDFValidationError(ValueError):
    """PDF 字节结构与 xref 偏移不一致，产物不合格。"""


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
    """把字符串或序列收敛为字符串列表（去空白、去空串、去重复保序）。"""
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, (list, tuple)):
        parts = [_as_text(item) for item in value]
    else:
        parts = []
    out: list[str] = []
    for part in parts:
        item = part.strip()
        if item and item not in out:
            out.append(item)
    return out


def _round(value: float, digits: int = 4) -> float:
    """统一保留位数，避免浮点尾差影响复算比对。"""
    return round(float(value) + 0.0, digits)


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


# ---------------------------------------------------------------------------
# 3. 文本规范化、相似度、摘要与时间戳内核
# ---------------------------------------------------------------------------


def normalize_space(value: Any) -> str:
    """把连续空白（含换行、制表）折叠为单个空格并去首尾。"""
    return WHITESPACE_RE.sub(" ", _as_text(value)).strip()


def fold_unicode(value: Any) -> str:
    """NFKC 兼容归一化，供标识符与文本比较使用。"""
    return unicodedata.normalize("NFKC", _as_text(value))


def compact_text(value: Any) -> str:
    """去掉全部非词字符（含空白与标点），用于子串包含判断。"""
    return NON_WORD_RE.sub("", fold_unicode(value).casefold())


def normalize_title(value: Any) -> str:
    """章节标题归一化：折叠空白、剔除标点、统一小写。"""
    text = fold_unicode(value).casefold()
    text = TITLE_PUNCT_RE.sub(" ", text)
    return normalize_space(text)


def token_set(value: Any) -> set[str]:
    """把文本切成词元集合（拉丁词 + 单个 CJK 字）。"""
    return {match.group(0)
            for match in TOKEN_RE.finditer(fold_unicode(value).casefold())}


def token_jaccard(left: Any, right: Any) -> float:
    """词元集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = token_set(left), token_set(right)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于位置串近似匹配。"""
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
    return 1 - levenshtein(a, b) / longest


def jaro_similarity(left: Any, right: Any) -> float:
    """Jaro 相似度（匹配窗口 + 转置计数）。"""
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
            if b_flags[j] or b[j] != ch:
                continue
            a_flags[i] = True
            b_flags[j] = True
            matches += 1
            break
    if matches == 0:
        return 0.0
    sequence_a = [a[i] for i in range(len(a)) if a_flags[i]]
    sequence_b = [b[j] for j in range(len(b)) if b_flags[j]]
    transpositions = sum(1 for x, y in zip(sequence_a, sequence_b) if x != y) // 2
    return (matches / len(a) + matches / len(b)
            + (matches - transpositions) / matches) / 3.0


def jaro_winkler(left: Any, right: Any, *, scale: float = 0.1,
                 max_prefix: int = 4) -> float:
    """Jaro-Winkler 相似度：对公共前缀加权。"""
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
    """文本的 SHA-256 十六进制摘要（UTF-8 编码）。"""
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

    支持 ``YYYY-MM-DD``、``YYYY-MM-DDTHH:MM``、``YYYY-MM-DDTHH:MM:SS``，
    可带 ``Z`` 或 ``+HH:MM`` / ``+HHMM`` 偏移，日与时之间可用 ``T`` 或空格。
    """
    raw = _as_text(value).strip()
    if not raw:
        raise ValueError("时间戳为空")
    match = TIMESTAMP_RE.match(raw)
    if not match:
        raise ValueError(f"无法解析的时间戳：{raw!r}")
    parts = match.groupdict()
    year = int(parts["y"])
    month = int(parts["m"])
    day = int(parts["d"])
    hour = int(parts["hh"]) if parts["hh"] is not None else 0
    minute = int(parts["mm"]) if parts["mm"] is not None else 0
    second = int(parts["ss"]) if parts["ss"] is not None else 0
    if hour > 23 or minute > 59 or second > 59:
        raise ValueError(f"时间戳时分秒越界：{raw!r}")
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
                raise ValueError(f"时区偏移越界：{raw!r}")
            delta = timedelta(hours=offset_hours, minutes=offset_minutes)
            tzinfo = timezone(sign * delta)
    try:
        return datetime(year, month, day, hour, minute, second, tzinfo=tzinfo)
    except ValueError as exc:
        raise ValueError(f"非法时间戳 {raw!r}: {exc}") from exc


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
    parts: list[str] = []
    if days:
        parts.append(f"{days} 天")
    if hours or days:
        parts.append(f"{hours} 小时")
    if minutes or hours or days:
        parts.append(f"{minutes} 分")
    parts.append(f"{secs} 秒")
    return " ".join(parts)


def parse_version(value: Any) -> int:
    """把版本号解析为正整数；无法解析时抛 ArchiveRecordError。"""
    text = _as_text(value).strip()
    if not text:
        raise ArchiveRecordError("版本号为空")
    match = VERSION_RE.match(text)
    if not match:
        raise ArchiveRecordError(f"无法解析的版本号：{text!r}")
    number = int(match.group(1))
    if number < 1:
        raise ArchiveRecordError(f"版本号必须为正整数：{text!r}")
    return number


def extract_comment_ids(text: Any) -> list[str]:
    """从文本中抽取形如 ``C-01`` 的标识符（保序去重）。

    这是**宽口径**的候选提取：回复信正文里除意见编号外还会出现条目编号、
    出处编号、审阅编号等同样带前缀的数字标识符。真正的「意见编号」由
    ``cross_check_upstream_comment_ids`` 按本步意见编号的前缀族做限定，
    因此这里不做更窄的猜测。
    """
    out: list[str] = []
    for match in COMMENT_ID_RE.finditer(_as_text(text)):
        token = match.group(0)
        if token not in out:
            out.append(token)
    return out


def identifier_prefix(token: Any) -> str:
    """取标识符的字母前缀（``C-01`` → ``C``）；无前缀时返回空串。"""
    text = _as_text(token).strip()
    head = text.split("-", 1)[0]
    return head if head.isalpha() else ""


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class RevisedSection:
    """返修稿中的一个章节。revised 标记该章是否被实质改动。"""

    section_id: str = ""
    title: str = ""
    body: str = ""
    revised: bool = False
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "title": self.title,
            "body": self.body,
            "body_chars": len(self.body),
            "body_sha256": sha256_text(self.body),
            "revised": self.revised,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisedSection":
        data = _as_mapping(payload)
        return cls(
            section_id=_as_text(data.get("section_id")).strip(),
            title=normalize_space(data.get("title")),
            body=_as_text(data.get("body")),
            revised=_as_bool(data.get("revised"), default=False),
            order=_as_int(data.get("order"), 0),
        )

    def normalized_title(self) -> str:
        """归一化后的章节标题。"""
        return normalize_title(self.title)


@dataclass
class ChangeEntry:
    """返修稿中的一条实质修订（修订说明的一条）。"""

    change_id: str = ""
    section_id: str = ""
    anchor: str = ""
    summary: str = ""
    substantive: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "section_id": self.section_id,
            "anchor": self.anchor,
            "summary": self.summary,
            "substantive": self.substantive,
            "anchor_sha256": sha256_text(self.anchor),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChangeEntry":
        data = _as_mapping(payload)
        return cls(
            change_id=_as_text(data.get("change_id")).strip(),
            section_id=_as_text(data.get("section_id")).strip(),
            anchor=normalize_space(data.get("anchor")),
            summary=normalize_space(data.get("summary")),
            substantive=_as_bool(data.get("substantive"), default=True),
        )


@dataclass
class ResponseEntry:
    """回复信终稿中的一条回应。"""

    entry_id: str = ""
    comment_id: str = ""
    response_text: str = ""
    change_location: str = ""
    revision_ref: str = ""
    reviewer_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "comment_id": self.comment_id,
            "reviewer_id": self.reviewer_id,
            "response_text": self.response_text,
            "response_chars": len(self.response_text),
            "response_sha256": sha256_text(self.response_text),
            "change_location": self.change_location,
            "revision_ref": self.revision_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseEntry":
        data = _as_mapping(payload)
        return cls(
            entry_id=_as_text(data.get("entry_id")).strip(),
            comment_id=_as_text(data.get("comment_id")).strip(),
            reviewer_id=_as_text(data.get("reviewer_id")).strip(),
            response_text=normalize_space(data.get("response_text")),
            change_location=normalize_space(data.get("change_location")),
            revision_ref=_as_text(data.get("revision_ref")).strip(),
        )


@dataclass
class CommitmentItem:
    """回复信中的承诺条目。"""

    commitment_id: str = ""
    comment_id: str = ""
    statement: str = ""
    status: str = COMMITMENT_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "commitment_id": self.commitment_id,
            "comment_id": self.comment_id,
            "statement": self.statement,
            "statement_chars": len(self.statement),
            "status": self.status,
            "status_label": COMMITMENT_STATUS_LABELS.get(
                self.status, "未登记状态"),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommitmentItem":
        data = _as_mapping(payload)
        status = _as_text(data.get("status")).strip().casefold()
        if status not in ALLOWED_COMMITMENT_STATUS:
            status = COMMITMENT_PENDING
        return cls(
            commitment_id=_as_text(data.get("commitment_id")).strip(),
            comment_id=_as_text(data.get("comment_id")).strip(),
            statement=normalize_space(data.get("statement")),
            status=status,
        )


@dataclass
class SubmissionRecord:
    """本次返修提交记录（研究者录入的事实）。"""

    venue: str = ""
    manuscript_id: str = ""
    manuscript_number: str = ""
    version: int = 0
    version_raw: str = ""
    submitted_at: str = ""
    manuscript_finalized_at: str = ""
    letter_finalized_at: str = ""
    status: str = SUBMISSION_PENDING
    submitter: str = ""
    decision_expected_at: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "venue": self.venue,
            "manuscript_id": self.manuscript_id,
            "manuscript_number": self.manuscript_number,
            "version": self.version,
            "version_raw": self.version_raw,
            "submitted_at": self.submitted_at,
            "manuscript_finalized_at": self.manuscript_finalized_at,
            "letter_finalized_at": self.letter_finalized_at,
            "status": self.status,
            "submitter": self.submitter,
            "decision_expected_at": self.decision_expected_at,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SubmissionRecord":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        if not version_raw:
            version_raw = _as_text(data.get("version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else 0
        except ArchiveRecordError:
            version = 0
        status = _as_text(data.get("status")).strip().casefold()
        if status not in ALLOWED_SUBMISSION_STATUS:
            status = SUBMISSION_PENDING
        return cls(
            venue=normalize_space(data.get("venue")),
            manuscript_id=_as_text(data.get("manuscript_id")).strip(),
            manuscript_number=_as_text(
                data.get("manuscript_number")).strip(),
            version=version,
            version_raw=version_raw,
            submitted_at=_as_text(data.get("submitted_at")).strip(),
            manuscript_finalized_at=_as_text(
                data.get("manuscript_finalized_at")).strip(),
            letter_finalized_at=_as_text(
                data.get("letter_finalized_at")).strip(),
            status=status,
            submitter=normalize_space(data.get("submitter")),
            decision_expected_at=_as_text(
                data.get("decision_expected_at")).strip(),
            notes=normalize_space(data.get("notes")),
        )

    def is_submitted(self) -> bool:
        """是否已登记为真实提交（状态 submitted 且提交时间非空）。"""
        return (self.status == SUBMISSION_SUBMITTED
                and bool(self.submitted_at))


@dataclass
class PriorSubmission:
    """历史上的一次提交记录（用于版本单调与编号唯一核对）。"""

    version: int = 0
    version_raw: str = ""
    manuscript_number: str = ""
    submitted_at: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "version_raw": self.version_raw,
            "manuscript_number": self.manuscript_number,
            "submitted_at": self.submitted_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PriorSubmission":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        if not version_raw:
            version_raw = _as_text(data.get("version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else 0
        except ArchiveRecordError:
            version = 0
        return cls(
            version=version,
            version_raw=version_raw,
            manuscript_number=_as_text(
                data.get("manuscript_number")).strip(),
            submitted_at=_as_text(data.get("submitted_at")).strip(),
            note=normalize_space(data.get("note")),
        )


@dataclass
class FileEntry:
    """随返修稿提交的一份文件。content 为录入正文，供程序独立复算摘要。"""

    name: str = ""
    sha256: str = ""
    size_bytes: int = 0
    content: str = ""
    role: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "role": self.role,
            "content": self.content,
            "content_chars": len(self.content),
            "content_sha256": sha256_text(self.content),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FileEntry":
        data = _as_mapping(payload)
        return cls(
            name=_as_text(data.get("name")).strip().replace("\\", "/"),
            sha256=_as_text(data.get("sha256")).strip().lower(),
            size_bytes=_as_int(data.get("size_bytes"), 0),
            content=_as_text(data.get("content")),
            role=normalize_space(data.get("role")),
        )

    def recomputed_sha256(self) -> str:
        """按录入正文重新计算的 SHA-256。"""
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    def recomputed_size(self) -> int:
        """按录入正文重新计算的字节数。"""
        return len(self.content.encode("utf-8"))

    def hash_format_ok(self) -> bool:
        """登记的 SHA-256 是否为 64 位十六进制。"""
        return bool(SHA256_HEX_RE.match(self.sha256 or ""))


@dataclass
class CorrespondenceRow:
    """一条回复信回应在「修订—回复」对应表中的逐条结论。"""

    entry_id: str = ""
    comment_id: str = ""
    change_location: str = ""
    revision_ref: str = ""
    locate_status: str = LOCATE_UNMATCHED
    located_section_id: str = ""
    covered_change_ids: list[str] = field(default_factory=list)
    matched_similarity: float = 0.0
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "comment_id": self.comment_id,
            "change_location": self.change_location,
            "revision_ref": self.revision_ref,
            "locate_status": self.locate_status,
            "locate_label": LOCATE_LABELS.get(self.locate_status, self.locate_status),
            "located_section_id": self.located_section_id,
            "covered_change_ids": list(self.covered_change_ids),
            "covered_total": len(self.covered_change_ids),
            "matched_similarity": _round(self.matched_similarity),
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CorrespondenceRow":
        data = _as_mapping(payload)
        return cls(
            entry_id=_as_text(data.get("entry_id")),
            comment_id=_as_text(data.get("comment_id")),
            change_location=_as_text(data.get("change_location")),
            revision_ref=_as_text(data.get("revision_ref")),
            locate_status=_as_text(data.get("locate_status")) or LOCATE_UNMATCHED,
            located_section_id=_as_text(data.get("located_section_id")),
            covered_change_ids=_as_text_list(data.get("covered_change_ids")),
            matched_similarity=float(data.get("matched_similarity", 0.0) or 0.0),
            detail=_as_text(data.get("detail")),
        )


@dataclass
class CoverageReport:
    """一一对应与反向覆盖的整体结论。"""

    rows: list[CorrespondenceRow] = field(default_factory=list)
    change_ids: list[str] = field(default_factory=list)
    matched_change_ids: list[str] = field(default_factory=list)
    uncovered_change_ids: list[str] = field(default_factory=list)
    unmatched_entry_ids: list[str] = field(default_factory=list)
    matching_pairs: list[list[str]] = field(default_factory=list)
    matching_size: int = 0
    forward_ok: bool = False
    reverse_ok: bool = False
    one_to_one: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": [row.to_dict() for row in self.rows],
            "change_ids": list(self.change_ids),
            "matched_change_ids": list(self.matched_change_ids),
            "uncovered_change_ids": list(self.uncovered_change_ids),
            "unmatched_entry_ids": list(self.unmatched_entry_ids),
            "matching_pairs": [list(pair) for pair in self.matching_pairs],
            "matching_size": self.matching_size,
            "response_total": len(self.rows),
            "change_total": len(self.change_ids),
            "forward_ok": self.forward_ok,
            "reverse_ok": self.reverse_ok,
            "one_to_one": self.one_to_one,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoverageReport":
        data = _as_mapping(payload)
        return cls(
            rows=[CorrespondenceRow.from_dict(item)
                  for item in _as_sequence(data.get("rows"))],
            change_ids=_as_text_list(data.get("change_ids")),
            matched_change_ids=_as_text_list(data.get("matched_change_ids")),
            uncovered_change_ids=_as_text_list(data.get("uncovered_change_ids")),
            unmatched_entry_ids=_as_text_list(data.get("unmatched_entry_ids")),
            matching_pairs=[[_as_text(item) for item in pair]
                            for pair in _as_sequence(data.get("matching_pairs"))],
            matching_size=_as_int(data.get("matching_size"), 0),
            forward_ok=_as_bool(data.get("forward_ok"), default=False),
            reverse_ok=_as_bool(data.get("reverse_ok"), default=False),
            one_to_one=_as_bool(data.get("one_to_one"), default=False),
            issues=_as_text_list(data.get("issues")),
        )


@dataclass
class ArchiveCheck:
    """提交记录存档核对结论。"""

    version: int = 0
    version_monotonic: bool = False
    highest_prior_version: int = 0
    number_present: bool = False
    number_unique: bool = False
    number_status: str = STATUS_MISSING
    duplicate_numbers: list[str] = field(default_factory=list)
    submitted_at_present: bool = False
    not_before_letter: bool = False
    not_before_manuscript: bool = False
    decision_window_ok: bool = False
    pending_fields: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    status: str = STATUS_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "version_monotonic": self.version_monotonic,
            "highest_prior_version": self.highest_prior_version,
            "number_present": self.number_present,
            "number_unique": self.number_unique,
            "number_status": self.number_status,
            "duplicate_numbers": list(self.duplicate_numbers),
            "submitted_at_present": self.submitted_at_present,
            "not_before_letter": self.not_before_letter,
            "not_before_manuscript": self.not_before_manuscript,
            "decision_window_ok": self.decision_window_ok,
            "pending_fields": list(self.pending_fields),
            "issues": list(self.issues),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ArchiveCheck":
        data = _as_mapping(payload)
        return cls(
            version=_as_int(data.get("version"), 0),
            version_monotonic=_as_bool(data.get("version_monotonic"),
                                       default=False),
            highest_prior_version=_as_int(data.get("highest_prior_version"), 0),
            number_present=_as_bool(data.get("number_present"), default=False),
            number_unique=_as_bool(data.get("number_unique"), default=False),
            number_status=_as_text(data.get("number_status")) or STATUS_MISSING,
            duplicate_numbers=_as_text_list(data.get("duplicate_numbers")),
            submitted_at_present=_as_bool(data.get("submitted_at_present"),
                                          default=False),
            not_before_letter=_as_bool(data.get("not_before_letter"),
                                       default=False),
            not_before_manuscript=_as_bool(data.get("not_before_manuscript"),
                                            default=False),
            decision_window_ok=_as_bool(data.get("decision_window_ok"),
                                        default=False),
            pending_fields=_as_text_list(data.get("pending_fields")),
            issues=_as_text_list(data.get("issues")),
            status=_as_text(data.get("status")) or STATUS_PENDING,
        )


@dataclass
class ManifestCheck:
    """一份文件的清单复算结论。"""

    name: str = ""
    declared_sha256: str = ""
    recomputed_sha256: str = ""
    declared_size: int = 0
    recomputed_size: int = 0
    sha256_match: bool = False
    size_match: bool = False
    required_document: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "declared_sha256": self.declared_sha256,
            "recomputed_sha256": self.recomputed_sha256,
            "declared_size": self.declared_size,
            "recomputed_size": self.recomputed_size,
            "sha256_match": self.sha256_match,
            "size_match": self.size_match,
            "required_document": self.required_document,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManifestCheck":
        data = _as_mapping(payload)
        return cls(
            name=_as_text(data.get("name")),
            declared_sha256=_as_text(data.get("declared_sha256")),
            recomputed_sha256=_as_text(data.get("recomputed_sha256")),
            declared_size=_as_int(data.get("declared_size"), 0),
            recomputed_size=_as_int(data.get("recomputed_size"), 0),
            sha256_match=_as_bool(data.get("sha256_match"), default=False),
            size_match=_as_bool(data.get("size_match"), default=False),
            required_document=_as_bool(data.get("required_document"),
                                       default=False),
            issues=_as_text_list(data.get("issues")),
        )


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


def parse_sections(raw: Any) -> list[RevisedSection]:
    """解析返修稿章节；编号重复、缺标题一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ManuscriptStructureError("返修稿章节列表为空，无法核对修订位置")
    sections: list[RevisedSection] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ManuscriptStructureError(
                f"第 {index + 1} 个章节不是对象（收到 {type(item).__name__}）")
        section = RevisedSection.from_dict(item)
        section.order = index + 1
        if not section.section_id:
            raise ManuscriptStructureError(
                f"第 {index + 1} 个章节缺少 section_id")
        if not section.title:
            raise ManuscriptStructureError(
                f"第 {index + 1} 个章节缺少 title")
        if section.section_id in seen:
            raise ManuscriptStructureError(
                f"章节编号重复：{section.section_id}")
        seen.add(section.section_id)
        sections.append(section)
    return sections


def parse_changes(raw: Any, sections: Sequence[RevisedSection]) -> list[ChangeEntry]:
    """解析修订说明条目；编号重复、锚点缺失、归属章节不存在一律抛错。"""
    items = _as_sequence(raw)
    changes: list[ChangeEntry] = []
    seen: set[str] = set()
    section_ids = {section.section_id for section in sections}
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ManuscriptStructureError(
                f"第 {index + 1} 条修订说明不是对象（收到 {type(item).__name__}）")
        change = ChangeEntry.from_dict(item)
        if not change.change_id:
            raise ManuscriptStructureError(
                f"第 {index + 1} 条修订说明缺少 change_id")
        if change.change_id in seen:
            raise ManuscriptStructureError(
                f"修订编号重复：{change.change_id}")
        seen.add(change.change_id)
        if not change.section_id:
            raise ManuscriptStructureError(
                f"修订 {change.change_id} 缺少 section_id")
        if change.section_id not in section_ids:
            raise ManuscriptStructureError(
                f"修订 {change.change_id} 指向不存在的章节 "
                f"{change.section_id}")
        if not change.anchor:
            raise ManuscriptStructureError(
                f"修订 {change.change_id} 缺少 anchor（无法在正文中定位）")
        changes.append(change)
    if not changes:
        raise ManuscriptStructureError("修订说明列表为空，无法做反向覆盖核对")
    return changes


def parse_responses(raw: Any) -> list[ResponseEntry]:
    """解析回复信终稿条目；编号重复、缺回应正文、缺修改位置一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ResponseLetterError("回复信条目列表为空，无法做一一对应核对")
    responses: list[ResponseEntry] = []
    seen_ids: set[str] = set()
    seen_comments: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ResponseLetterError(
                f"第 {index + 1} 条回复不是对象（收到 {type(item).__name__}）")
        entry = ResponseEntry.from_dict(item)
        if not entry.entry_id:
            raise ResponseLetterError(
                f"第 {index + 1} 条回复缺少 entry_id")
        if entry.entry_id in seen_ids:
            raise ResponseLetterError(f"回复条目编号重复：{entry.entry_id}")
        seen_ids.add(entry.entry_id)
        if not entry.comment_id:
            raise ResponseLetterError(
                f"回复 {entry.entry_id} 缺少 comment_id")
        if entry.comment_id in seen_comments:
            raise ResponseLetterError(
                f"意见编号在回复信中重复：{entry.comment_id}")
        seen_comments.add(entry.comment_id)
        if not entry.response_text:
            raise ResponseLetterError(
                f"回复 {entry.entry_id} 缺少 response_text")
        if not entry.change_location:
            raise ResponseLetterError(
                f"回复 {entry.entry_id} 缺少 change_location")
        responses.append(entry)
    return responses


def parse_commitments(raw: Any) -> list[CommitmentItem]:
    """解析承诺清单；编号重复、缺陈述一律抛错。"""
    items = _as_sequence(raw)
    commitments: list[CommitmentItem] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ResponseLetterError(
                f"第 {index + 1} 条承诺不是对象（收到 {type(item).__name__}）")
        commitment = CommitmentItem.from_dict(item)
        if not commitment.commitment_id:
            raise ResponseLetterError(
                f"第 {index + 1} 条承诺缺少 commitment_id")
        if commitment.commitment_id in seen:
            raise ResponseLetterError(
                f"承诺编号重复：{commitment.commitment_id}")
        seen.add(commitment.commitment_id)
        if not commitment.statement:
            raise ResponseLetterError(
                f"承诺 {commitment.commitment_id} 缺少 statement")
        commitments.append(commitment)
    return commitments


def parse_files(raw: Any) -> list[FileEntry]:
    """解析文件清单；重名、缺内容一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ManifestConsistencyError("文件清单为空，无法做摘要复算")
    files: list[FileEntry] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ManifestConsistencyError(
                f"第 {index + 1} 份文件不是对象（收到 {type(item).__name__}）")
        entry = FileEntry.from_dict(item)
        if not entry.name:
            raise ManifestConsistencyError(
                f"第 {index + 1} 份文件缺少 name")
        if entry.name in seen:
            raise ManifestConsistencyError(f"文件清单存在重名：{entry.name}")
        seen.add(entry.name)
        if not entry.content:
            raise ManifestConsistencyError(
                f"文件 {entry.name} 没有录入正文，无法独立复算 SHA-256")
        files.append(entry)
    return files


def parse_submission(payload: Mapping[str, Any]) -> SubmissionRecord:
    """解析本次返修提交记录。"""
    data = _as_mapping(payload)
    record = SubmissionRecord.from_dict(data)
    if not record.venue:
        raise ArchiveRecordError("提交记录缺少 venue")
    if not record.manuscript_id:
        raise ArchiveRecordError("提交记录缺少 manuscript_id")
    if record.version_raw and record.version <= 0:
        raise ArchiveRecordError(
            f"提交记录的版本号无法解析：{record.version_raw!r}")
    return record


def parse_prior_submissions(raw: Any) -> list[PriorSubmission]:
    """解析历史提交记录；版本号无法解析一律抛错。"""
    items = _as_sequence(raw)
    priors: list[PriorSubmission] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ArchiveRecordError(
                f"第 {index + 1} 条历史提交不是对象"
                f"（收到 {type(item).__name__}）")
        prior = PriorSubmission.from_dict(item)
        if prior.version_raw and prior.version <= 0:
            raise ArchiveRecordError(
                f"历史提交版本号无法解析：{prior.version_raw!r}")
        priors.append(prior)
    return priors


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型，缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise ResubmissionSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    sections = parse_sections(data.get("revised_manuscript", {}).get("sections")
                              if isinstance(data.get("revised_manuscript"),
                                           Mapping) else None)
    changes = parse_changes(
        data.get("revised_manuscript", {}).get("change_log")
        if isinstance(data.get("revised_manuscript"), Mapping) else None,
        sections)
    responses = parse_responses(data.get("response_letter_entries"))
    commitments = parse_commitments(data.get("commitments"))
    files = parse_files(data.get("file_manifest"))
    record = parse_submission(_as_mapping(data.get("submission")))
    priors = parse_prior_submissions(data.get("prior_submissions"))
    human = _as_mapping(data.get("human_confirmation"))
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "sections": sections,
        "changes": changes,
        "responses": responses,
        "commitments": commitments,
        "files": files,
        "submission": record,
        "priors": priors,
        "human_confirmed_by": normalize_space(human.get("confirmed_by")),
        "human_confirmed_at": _as_text(human.get("confirmed_at")).strip(),
        "human_note": normalize_space(human.get("note")),
        "upstream_note": normalize_space(data.get("upstream_note")),
    }


# ---------------------------------------------------------------------------
# 6. 核心算法一：修改位置定位（字符串锚点定位）
# ---------------------------------------------------------------------------


def manuscript_full_text(sections: Sequence[RevisedSection]) -> str:
    """把返修稿所有章节拼成可做子串检索的全文。"""
    chunks: list[str] = []
    for section in sections:
        chunks.append(f"{section.section_id} {section.title}")
        chunks.append(section.body)
    return "\n".join(chunks)


def locate_revision_anchor(location: Any,
                           sections: Sequence[RevisedSection],
                           changes: Sequence[ChangeEntry],
                           full_text: str) -> tuple[str, str, list[str], float, str]:
    """在返修稿中定位回复信声称的修改位置。

    判定顺序（先精确后宽松）：
        1. 章节编号完全一致 → ``matched_section_id``；
        2. 章节标题归一化后一致 → ``matched_section_title``；
        3. 与某条修订说明的 anchor 归一化后一致 → ``matched_change_anchor``；
        4. 是返修稿全文的子串 → ``matched_manuscript_text``；
        5. 以上皆不成立 → ``unmatched``（声称的位置在返修稿中不存在）。

    返回 (定位状态, 命中的章节编号, 覆盖的修订编号列表, 相似度, 说明)。
    """
    raw = normalize_space(location)
    if not raw:
        return (LOCATE_EMPTY, "", [], 0.0, "修改位置为空，无法在返修稿中定位")

    folded = fold_unicode(raw).casefold()
    for section in sections:
        if section.section_id.casefold() == folded:
            covered = [change.change_id for change in changes
                       if change.section_id == section.section_id]
            return (LOCATE_SECTION_ID, section.section_id, covered, 1.0,
                    f"章节编号 {section.section_id} 在返修稿中存在")

    title_key = normalize_title(raw)
    if title_key:
        best_section: RevisedSection | None = None
        best_score = 0.0
        for section in sections:
            score = jaro_winkler(title_key, section.normalized_title())
            if score > best_score:
                best_score = score
                best_section = section
        if best_section is not None and best_score >= 0.92:
            covered = [change.change_id for change in changes
                       if change.section_id == best_section.section_id]
            return (LOCATE_SECTION_TITLE, best_section.section_id, covered,
                    _round(best_score),
                    f"章节标题归一化后与 {best_section.section_id} 匹配")

    anchor_key = normalize_title(raw)
    for change in changes:
        if normalize_title(change.anchor) == anchor_key and anchor_key:
            return (LOCATE_CHANGE_ANCHOR, change.section_id,
                    [change.change_id], 1.0,
                    f"与修订 {change.change_id} 的锚点一致")

    compact_full = compact_text(full_text)
    compact_raw = compact_text(raw)
    if compact_raw and compact_raw in compact_full:
        section_id = ""
        for section in sections:
            if compact_raw in compact_text(section.body) or \
                    compact_raw in compact_text(section.title):
                section_id = section.section_id
                break
        covered = [change.change_id for change in changes
                   if change.section_id == section_id]
        return (LOCATE_MANUSCRIPT_TEXT, section_id, covered, 1.0,
                "声称的位置是返修稿全文的子串")

    return (LOCATE_UNMATCHED, "", [], 0.0,
            f"修改位置 {raw!r} 在返修稿的章节编号、章节标题、修订锚点"
            "与正文中均未找到")


# ---------------------------------------------------------------------------
# 7. 核心算法二：一一对应 + 反向覆盖
# ---------------------------------------------------------------------------


def max_bipartite_matching(left_ids: Sequence[str],
                            edges: Mapping[str, Sequence[str]]
                            ) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Kuhn（增广路）最大二部匹配。

    左部为回复条目，右部为修订条目；``edges`` 给出左部每个节点可达的右部
    节点。返回 (匹配对列表, 右部节点到左部节点的映射)。算法是确定性的，
    同一输入必然得到同一匹配。
    """
    match_right: dict[str, str] = {}

    def augment(node: str, visited: set[str]) -> bool:
        for neighbour in edges.get(node, ()):
            if neighbour in visited:
                continue
            visited.add(neighbour)
            if neighbour not in match_right or \
                    augment(match_right[neighbour], visited):
                match_right[neighbour] = node
                return True
        return False

    for node in left_ids:
        augment(node, set())

    pairs: list[tuple[str, str]] = []
    for right in sorted(match_right):
        pairs.append((match_right[right], right))
    pairs.sort()
    return pairs, match_right


def build_correspondence(responses: Sequence[ResponseEntry],
                         sections: Sequence[RevisedSection],
                         changes: Sequence[ChangeEntry]) -> CoverageReport:
    """构建「修订版 ↔ 回复信」一一对应与反向覆盖结论。

    * 正向（forward_ok）：每条回应都能在返修稿中定位到修改位置，且至少覆盖
      一条修订条目；
    * 反向（reverse_ok）：每条实质修订条目都被至少一条回应覆盖，反向差集
      （未被覆盖的修订）必须为空；
    * 一一对应（one_to_one）：最大二部匹配覆盖全部回应与全部修订，且正反
      两向均成立。
    """
    full_text = manuscript_full_text(sections)
    rows: list[CorrespondenceRow] = []
    edges: dict[str, list[str]] = {}
    unmatched: list[str] = []
    covered_by_change: dict[str, list[str]] = {
        change.change_id: [] for change in changes}

    for entry in responses:
        status, section_id, covered, similarity, detail = locate_revision_anchor(
            entry.change_location, sections, changes, full_text)
        if status == LOCATE_UNMATCHED or status == LOCATE_EMPTY:
            unmatched.append(entry.entry_id)
            covered = []
        # revision_ref 显式登记时，以登记的修订为准（更精确）。
        if entry.revision_ref:
            known = {change.change_id for change in changes}
            if entry.revision_ref in known:
                covered = [entry.revision_ref]
                target = next(change for change in changes
                              if change.change_id == entry.revision_ref)
                section_id = target.section_id
            else:
                status = LOCATE_UNMATCHED
                covered = []
                unmatched.append(entry.entry_id)
                detail = (f"登记的修订编号 {entry.revision_ref} "
                          "在返修稿的修订说明中不存在")
        for change_id in covered:
            covered_by_change[change_id].append(entry.entry_id)
        edges[entry.entry_id] = list(covered)
        rows.append(CorrespondenceRow(
            entry_id=entry.entry_id,
            comment_id=entry.comment_id,
            change_location=entry.change_location,
            revision_ref=entry.revision_ref,
            locate_status=status,
            located_section_id=section_id,
            covered_change_ids=list(covered),
            matched_similarity=similarity,
            detail=detail,
        ))

    uncovered = [change.change_id for change in changes
                 if not covered_by_change[change.change_id]]
    matched = [change.change_id for change in changes
               if covered_by_change[change.change_id]]

    forward_ok = (bool(rows) and not unmatched
                  and all(row.covered_change_ids for row in rows))
    reverse_ok = bool(changes) and not uncovered

    pairs, _ = max_bipartite_matching([row.entry_id for row in rows], edges)
    matching_size = len(pairs)
    one_to_one = (forward_ok and reverse_ok
                  and matching_size == len(rows) == len(changes))

    issues: list[str] = []
    for row in rows:
        if row.locate_status in (LOCATE_UNMATCHED, LOCATE_EMPTY):
            issues.append(f"回复 {row.entry_id} 声称的修改位置 "
                          f"{row.change_location!r} 无法在返修稿中定位")
        elif not row.covered_change_ids:
            issues.append(f"回复 {row.entry_id} 定位到章节 "
                          f"{row.located_section_id}，但未覆盖任何修订条目")
    for change_id in uncovered:
        issues.append(f"修订 {change_id} 未被回复信中的任何一条回应解释")

    return CoverageReport(
        rows=rows,
        change_ids=[change.change_id for change in changes],
        matched_change_ids=matched,
        uncovered_change_ids=uncovered,
        unmatched_entry_ids=unmatched,
        matching_pairs=[[left, right] for left, right in pairs],
        matching_size=matching_size,
        forward_ok=forward_ok,
        reverse_ok=reverse_ok,
        one_to_one=one_to_one,
        issues=issues,
    )


# ---------------------------------------------------------------------------
# 8. 核心算法三：承诺清单与回复信的挂接核对
# ---------------------------------------------------------------------------


def check_commitment_links(commitments: Sequence[CommitmentItem],
                           responses: Sequence[ResponseEntry],
                           coverage: CoverageReport) -> dict[str, Any]:
    """核对承诺条目是否都挂接到回复信条目，以及是否被兑现。

    * 承诺必须能对应到一条真实存在的回复意见（按意见编号挂接）；
    * 被标记为已兑现的承诺，其对应的修订条目必须确实被该回应覆盖；
    * 未兑现的承诺如实登记为 open，不被判成失败，也不被丢弃。
    """
    by_comment: dict[str, ResponseEntry] = {
        entry.comment_id: entry for entry in responses}
    covered_pairs = {(left, right)
                      for left, right in (tuple(pair)
                                          for pair in coverage.matching_pairs)}
    entry_covered: dict[str, list[str]] = {}
    for row in coverage.rows:
        entry_covered[row.entry_id] = list(row.covered_change_ids)

    dangling: list[str] = []
    fulfilled: list[str] = []
    open_items: list[str] = []
    unbacked: list[str] = []
    for commitment in commitments:
        entry = by_comment.get(commitment.comment_id)
        if entry is None:
            dangling.append(commitment.commitment_id)
            continue
        covered = entry_covered.get(entry.entry_id, [])
        if commitment.status == COMMITMENT_FULFILLED:
            if covered:
                fulfilled.append(commitment.commitment_id)
            else:
                unbacked.append(commitment.commitment_id)
        elif commitment.status == COMMITMENT_PROMISED:
            open_items.append(commitment.commitment_id)
    return {
        "total": len(commitments),
        "fulfilled_total": len(fulfilled),
        "open_total": len(open_items),
        "dangling_total": len(dangling),
        "unbacked_total": len(unbacked),
        "dangling_ids": dangling,
        "unbacked_ids": unbacked,
        "open_ids": open_items,
        "fulfilled_ids": fulfilled,
        "covered_pairs": len(covered_pairs),
    }


# ---------------------------------------------------------------------------
# 9. 核心算法四：提交记录存档核对
# ---------------------------------------------------------------------------


def check_submission_archive(record: SubmissionRecord,
                             priors: Sequence[PriorSubmission]) -> ArchiveCheck:
    """核对提交记录能否入档：版本单调、稿件编号唯一、时间不早于终稿。

    * 版本号必须严格大于全部历史提交版本（版本回退即判不合规）；
    * 稿件编号在全部提交记录中唯一（重复即判不合规）；
    * 提交时间不得早于回复信终稿定稿时间与返修稿定稿时间；
    * 缺字段时如实记为 pending，不以任何方式推断或补填。
    """
    check = ArchiveCheck(version=record.version)
    issues = check.issues

    highest = 0
    for prior in priors:
        highest = max(highest, prior.version)
    check.highest_prior_version = highest
    if record.version <= 0:
        issues.append("本次提交未登记版本号")
        check.pending_fields.append("version")
    elif highest and record.version <= highest:
        check.version_monotonic = False
        issues.append(f"版本号回退：本次为 {record.version}，"
                      f"历史最高为 {highest}")
    else:
        check.version_monotonic = True

    numbers = [prior.manuscript_number for prior in priors
               if prior.manuscript_number]
    if not record.manuscript_number:
        issues.append("本次提交未登记稿件编号")
        check.pending_fields.append("manuscript_number")
        check.number_present = False
        check.number_status = STATUS_MISSING
    else:
        check.number_present = True
        charset_ok = bool(MANUSCRIPT_NUMBER_RE.match(record.manuscript_number))
        if not charset_ok:
            issues.append("稿件编号含不允许的字符"
                          "（只允许字母、数字、点、下划线、连字符、斜杠）")
        duplicates = [number for number in numbers
                      if number.casefold() == record.manuscript_number.casefold()]
        check.duplicate_numbers = sorted(duplicates)
        check.number_unique = not duplicates
        if duplicates:
            issues.append("稿件编号与历史提交重复："
                          + ", ".join(sorted(duplicates)))
            check.number_status = STATUS_INVALID
        elif charset_ok:
            check.number_status = STATUS_OK
        else:
            check.number_status = STATUS_INVALID

    if not record.submitted_at:
        issues.append("本次提交未登记提交时间")
        check.pending_fields.append("submitted_at")
    else:
        check.submitted_at_present = True

    submitted: datetime | None = None
    if record.submitted_at:
        try:
            submitted = to_utc(parse_timestamp(record.submitted_at))
        except ValueError as exc:
            issues.append(f"提交时间无法解析：{exc}")

    for label, raw, field_name in (
            ("回复信终稿", record.letter_finalized_at, "not_before_letter"),
            ("返修稿", record.manuscript_finalized_at, "not_before_manuscript")):
        if not raw:
            continue
        try:
            moment = to_utc(parse_timestamp(raw))
        except ValueError as exc:
            issues.append(f"{label}定稿时间无法解析：{exc}")
            continue
        if submitted is None:
            setattr(check, field_name, False)
            continue
        if submitted < moment:
            issues.append(f"提交时间早于{label}定稿时间，时序不合法")
            setattr(check, field_name, False)
        else:
            setattr(check, field_name, True)

    if record.decision_expected_at:
        try:
            decision = to_utc(parse_timestamp(record.decision_expected_at))
        except ValueError as exc:
            issues.append(f"决定等待期限无法解析：{exc}")
        else:
            if submitted is None:
                check.decision_window_ok = False
            elif decision < submitted:
                issues.append("决定等待期限早于提交时间，时间窗不合法")
                check.decision_window_ok = False
            else:
                check.decision_window_ok = True
    else:
        check.pending_fields.append("decision_expected_at")

    hard_error = any("回退" in issue or "重复" in issue or "不合法" in issue
                     or "无法解析" in issue or "不允许" in issue
                     for issue in issues)
    if hard_error:
        check.status = STATUS_INVALID
    elif check.pending_fields:
        check.status = STATUS_PENDING
    else:
        check.status = STATUS_OK
    return check


def build_archive_ledger(record: SubmissionRecord,
                         priors: Sequence[PriorSubmission]) -> list[dict[str, Any]]:
    """把历次提交串成可复算的哈希链台账。

    每条记录的摘要 = sha256(记录字段 + 上一条的摘要)，因此任何一条被篡改
    都会使其后所有链摘要变化；链头可独立复算。
    """
    entries: list[dict[str, Any]] = []
    for index, prior in enumerate(sorted(priors,
                                         key=lambda item: (item.version,
                                                           item.submitted_at))):
        entries.append({
            "seq": index + 1,
            "kind": "prior_submission",
            "version": prior.version,
            "manuscript_number": prior.manuscript_number,
            "submitted_at": prior.submitted_at,
            "note": prior.note,
        })
    entries.append({
        "seq": len(entries) + 1,
        "kind": "resubmission",
        "version": record.version,
        "manuscript_number": record.manuscript_number,
        "submitted_at": record.submitted_at,
        "note": record.notes,
    })
    chain: list[dict[str, Any]] = []
    previous = "0" * 64
    for entry in entries:
        payload = dict(entry)
        payload["prev_hash"] = previous
        digest = sha256_obj(payload)
        record_row = dict(entry)
        record_row["prev_hash"] = previous
        record_row["record_sha256"] = digest
        chain.append(record_row)
        previous = digest
    return chain


def verify_archive_ledger(chain: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """独立复算哈希链：逐条重算摘要并与登记值比对。"""
    previous = "0" * 64
    mismatched: list[int] = []
    for row in chain:
        payload = {key: value for key, value in row.items()
                   if key not in ("prev_hash", "record_sha256")}
        payload["prev_hash"] = previous
        digest = sha256_obj(payload)
        if digest != _as_text(row.get("record_sha256")) or \
                _as_text(row.get("prev_hash")) != previous:
            mismatched.append(_as_int(row.get("seq"), 0))
        previous = digest
    return {
        "length": len(chain),
        "head_sha256": previous,
        "mismatched_seqs": mismatched,
        "consistent": not mismatched and bool(chain),
    }


# ---------------------------------------------------------------------------
# 10. 核心算法五：文件清单独立复算
# ---------------------------------------------------------------------------


def check_file_manifest(files: Sequence[FileEntry]) -> list[ManifestCheck]:
    """逐份文件独立复算 SHA-256 与字节数，并与登记值比对。"""
    checks: list[ManifestCheck] = []
    for entry in files:
        row = ManifestCheck(
            name=entry.name,
            declared_sha256=entry.sha256,
            declared_size=entry.size_bytes,
            required_document=entry.name in REQUIRED_DOCUMENT_NAMES,
        )
        recomputed = entry.recomputed_sha256()
        row.recomputed_sha256 = recomputed
        row.recomputed_size = entry.recomputed_size()
        if not entry.hash_format_ok():
            row.issues.append("登记的 SHA-256 不是 64 位十六进制")
        else:
            row.sha256_match = recomputed == entry.sha256
            if not row.sha256_match:
                row.issues.append(
                    f"复算摘要与登记值不一致：登记 {entry.sha256[:16]}…，"
                    f"复算 {recomputed[:16]}…")
        row.size_match = entry.size_bytes == row.recomputed_size
        if not row.size_match:
            row.issues.append(
                f"复算字节数与登记值不一致：登记 {entry.size_bytes}，"
                f"复算 {row.recomputed_size}")
        checks.append(row)
    return checks


def check_manifest_against_content(files: Sequence[FileEntry],
                                   sections: Sequence[RevisedSection],
                                   changes: Sequence[ChangeEntry],
                                   responses: Sequence[ResponseEntry]
                                   ) -> dict[str, Any]:
    """用清单里的正文反过来印证「返修稿 ↔ 回复信」的对应关系。

    * 修订说明的每条 anchor 必须出现在 manuscript_revised.md 的登记正文中；
    * 回复信每条的修改位置必须出现在 response_letter_final.md 的登记正文中；
    * 两者都不成立时，说明清单与材料互相矛盾，如实记为不一致。
    """
    by_name = {entry.name: entry for entry in files}
    manuscript = by_name.get("manuscript_revised.md")
    letter = by_name.get("response_letter_final.md")
    missing_anchor: list[str] = []
    missing_location: list[str] = []
    if manuscript is not None:
        body = compact_text(manuscript.content)
        for change in changes:
            if compact_text(change.anchor) not in body:
                missing_anchor.append(change.change_id)
    if letter is not None:
        body = compact_text(letter.content)
        for entry in responses:
            if compact_text(entry.change_location) not in body:
                missing_location.append(entry.entry_id)
    return {
        "verifiable": manuscript is not None and letter is not None,
        "manuscript_file_present": manuscript is not None,
        "letter_file_present": letter is not None,
        "missing_anchor_ids": missing_anchor,
        "missing_location_entry_ids": missing_location,
        "consistent": (not missing_anchor and not missing_location
                       and manuscript is not None and letter is not None),
        "detail": ("已用登记正文的独立复算结果与清单摘要互相印证"
                   if manuscript is not None and letter is not None
                   else "清单中缺少返修稿或回复信正文文件，无法做内容印证"),
    }


def cross_check_upstream_comment_ids(
        responses: Sequence[ResponseEntry],
        upstream: Mapping[str, Any]) -> dict[str, Any]:
    """把回复信条目的意见编号与上游 095 终稿中出现过的编号对照。

    上游不可用时**不判失败**——「没有可比对的基准」不等于「编号对不上」。
    此时如实记录 unverifiable 与原因；上游可用时，记录双方编号集合的
    交集与差集，供人工判断是否存在漏回应或凭空回应。
    """
    upstream_ids = _as_text_list(upstream.get("comment_ids"))
    local_ids = [entry.comment_id for entry in responses]
    if not bool(upstream.get("available")):
        return {
            "verifiable": False,
            "upstream_comment_ids": [],
            "local_comment_ids": list(local_ids),
            "matched_comment_ids": [],
            "local_only_comment_ids": [],
            "upstream_only_comment_ids": [],
            "all_local_answered": False,
            "detail": ("上游 095 产物不可用，未做意见编号对照"
                       "（不据此判定回复信缺失回应）"),
        }
    # 只把「与本步意见编号同前缀族」的上游标识符当作意见编号：
    # 回复信正文里还有条目编号 / 出处编号 / 审阅编号等同样带前缀的数字
    # 标识符，它们不是审稿意见，混进来会让差集变成噪声。
    local_prefixes = {identifier_prefix(item) for item in local_ids}
    local_prefixes.discard("")
    upstream_set = {item for item in upstream_ids
                    if identifier_prefix(item) in local_prefixes}
    local_set = set(local_ids)
    matched = sorted(local_set & upstream_set)
    local_only = sorted(local_set - upstream_set)
    upstream_only = sorted(upstream_set - local_set)
    return {
        "verifiable": True,
        "upstream_comment_ids": sorted(upstream_set),
        "upstream_prefix_family": sorted(local_prefixes),
        "local_comment_ids": list(local_ids),
        "matched_comment_ids": matched,
        "local_only_comment_ids": local_only,
        "upstream_only_comment_ids": upstream_only,
        "all_local_answered": not local_only,
        "detail": ("已按上游 095 终稿中出现的同族意见编号逐条对照"),
    }


# ---------------------------------------------------------------------------
# 11. 纯标准库 PDF 1.4 写入器
# ---------------------------------------------------------------------------


def ascii_transliterate(value: Any) -> str:
    """把非 ASCII 字符确定性转写为 ``[U+XXXX]`` / ``[U+XXXXXXXX]``。

    Helvetica/WinAnsi 无法呈现 CJK，因此 PDF 内容流只承载 ASCII。该转写
    是一一对应、可逆的（见 ``ascii_restore``），不是省略、截断或占位；完整
    中文全文另见同名 ``.md``。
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
    """按 PDF 安全字符宽度把一行折成多行；片段不从一个词中间切开。"""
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


def pdf_line_style(line: str) -> tuple[str, int, str]:
    """按行首标记决定字体与字号；返回 (字体名, 字号, 正文)。"""
    if line.startswith(PDF_TITLE_MARKER):
        return "F2", PDF_TITLE_FONT_SIZE, line[len(PDF_TITLE_MARKER):]
    if line.startswith(PDF_SECTION_MARKER):
        return "F2", PDF_SECTION_FONT_SIZE, line[len(PDF_SECTION_MARKER):]
    return "F1", PDF_FONT_SIZE, line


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
    current_size = font_size
    for index, raw in enumerate(page_lines):
        font, size, text = pdf_line_style(raw)
        safe = pdf_escape(text if text else " ")
        if font != current_font or size != current_size:
            parts.append(f"/{font} {size} Tf")
            current_font = font
            current_size = size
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
    """把对象体装配成完整 PDF 字节，并计算真实字节偏移的 xref 表。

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
    """生成 PDF /CreationDate 所需的 ``D:YYYYMMDDHHmmSSZ`` 格式（UTC）。"""
    raw = _as_text(value).strip()
    moment: datetime | None = None
    if raw:
        try:
            moment = parse_timestamp(raw)
        except ValueError:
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
    """从逻辑行生成完整合法的 PDF 1.4 文档。

    对象编号：1=Catalog，2=Pages，3=Font(F1)，4=Font(F2)，5=Info，
    之后每页占两个对象（Page + Contents）。
    """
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
        f"/Creator (Step096-Resubmission) "
        f"/CreationDate ({pdf_date_string(creation_date)}) >>"
    ).encode("ascii")
    return assemble_pdf(bodies, total_objects, root_id=catalog_id,
                        info_id=info_id, page_count=page_count,
                        title=title, author=author)


def pdf_object_offsets(payload: bytes) -> dict[int, int]:
    """从 PDF 字节解析 xref 表，返回 ``{对象号: 字节偏移}``。"""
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
        "content_operators_ok": (b"BT" in payload and b"ET" in payload
                                 and b" Tf" in payload and b"Tm" in payload),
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


def receipt_logical_lines(bundle: Mapping[str, Any],
                           coverage: CoverageReport,
                           archive: ArchiveCheck,
                           manifest_rows: Sequence[ManifestCheck],
                           manifest_content: Mapping[str, Any],
                           commitment_check: Mapping[str, Any],
                           upstream_summary: Mapping[str, Any],
                           ledger_check: Mapping[str, Any]) -> list[str]:
    """把回执内容渲染成 PDF 逻辑行（随后由 wrap_for_pdf 转写并折行）。"""
    record: SubmissionRecord = bundle["submission"]
    sections: list[RevisedSection] = bundle["sections"]
    changes: list[ChangeEntry] = bundle["changes"]
    responses: list[ResponseEntry] = bundle["responses"]
    lines: list[str] = []
    lines.append("# RESUBMISSION RECEIPT / 返修提交回执")
    lines.append(f"Step 096 resubmission | Venue: {record.venue}")
    lines.append(f"Manuscript id: {record.manuscript_id}")
    lines.append(f"Manuscript number: {record.manuscript_number or 'PENDING'}")
    lines.append(f"Revision version: {record.version_raw or 'PENDING'}")
    lines.append(f"Submitted at: {record.submitted_at or 'PENDING'}")
    lines.append(f"Manuscript finalized at: "
                 f"{record.manuscript_finalized_at or 'PENDING'}")
    lines.append(f"Response letter finalized at: "
                 f"{record.letter_finalized_at or 'PENDING'}")
    lines.append(f"Decision expected at: "
                 f"{record.decision_expected_at or 'PENDING'}")
    lines.append(f"Submitter: {record.submitter or 'PENDING'}")
    lines.append(f"Submission status: {record.status}")
    lines.append(f"Overall state: {bundle['overall_state']}")
    lines.append(f"Data origin: {bundle['data_origin']} | Mode: {bundle['mode']}")
    lines.append(f"Generated at: {bundle['generated_at']}")
    lines.append(f"Fingerprint: {bundle['fingerprint']}")
    lines.append("")
    lines.append("## OFFLINE NOTICE / 离线声明")
    lines.append(OFFLINE_TAG)
    lines.append(OFFLINE_STATEMENT)
    lines.append(ARCHIVE_STATEMENT)
    lines.append(PENDING_STATEMENT)
    lines.append("")
    lines.append("## CORRESPONDENCE CHECK / 一一对应核对")
    lines.append(CORRESPONDENCE_TAG)
    lines.append(COVERAGE_TAG)
    lines.append(f"Response entries: {len(responses)} | "
                 f"Revised sections: {len(sections)} | "
                 f"Change entries: {len(changes)}")
    lines.append(f"Forward ok: {coverage.forward_ok} | "
                 f"Reverse ok: {coverage.reverse_ok} | "
                 f"One-to-one: {coverage.one_to_one}")
    lines.append(f"Maximum matching size: {coverage.matching_size} "
                 f"(responses {len(responses)}, changes {len(changes)})")
    lines.append(f"Unmatched response entries: "
                 f"{', '.join(coverage.unmatched_entry_ids) or 'none'}")
    lines.append(f"Uncovered change entries (reverse difference): "
                 f"{', '.join(coverage.uncovered_change_ids) or 'none'}")
    for row in coverage.rows:
        lines.append(
            f"  [{row.entry_id}] comment {row.comment_id} | "
            f"location {row.change_location} | {row.locate_status} "
            f"| section {row.located_section_id or '-'} "
            f"| covered: {', '.join(row.covered_change_ids) or 'none'} "
            f"| sim {row.matched_similarity}")
    for issue in coverage.issues:
        lines.append(f"  - {issue}")
    lines.append("")
    lines.append("## COMMITMENTS / 承诺清单")
    lines.append(f"Commitment total: {commitment_check.get('total', 0)} | "
                 f"fulfilled: {commitment_check.get('fulfilled_total', 0)} | "
                 f"open: {commitment_check.get('open_total', 0)}")
    lines.append(f"Dangling commitments: "
                 f"{', '.join(commitment_check.get('dangling_ids', [])) or 'none'}")
    lines.append(f"Unbacked fulfilled commitments: "
                 f"{', '.join(commitment_check.get('unbacked_ids', [])) or 'none'}")
    lines.append("")
    lines.append("## SUBMISSION ARCHIVE / 提交记录存档")
    lines.append(ARCHIVE_TAG)
    lines.append(f"Archive status: {archive.status}")
    lines.append(f"Version monotonic: {archive.version_monotonic} "
                 f"(current {archive.version}, highest prior "
                 f"{archive.highest_prior_version})")
    lines.append(f"Manuscript number unique: {archive.number_unique} "
                 f"| status {archive.number_status} "
                 f"| duplicates: {', '.join(archive.duplicate_numbers) or 'none'}")
    lines.append(f"Submitted at present: {archive.submitted_at_present} "
                 f"| not before letter: {archive.not_before_letter} "
                 f"| not before manuscript: {archive.not_before_manuscript}")
    lines.append(f"Decision window ok: {archive.decision_window_ok}")
    lines.append(f"Pending fields: {', '.join(archive.pending_fields) or 'none'}")
    for issue in archive.issues:
        lines.append(f"  - {issue}")
    lines.append(f"Archive ledger length: {ledger_check.get('length', 0)} | "
                 f"chain consistent: {ledger_check.get('consistent')} | "
                 f"head {str(ledger_check.get('head_sha256', ''))[:16]}")
    lines.append("")
    lines.append("## FILE MANIFEST / 文件清单复算")
    lines.append(MANIFEST_TAG)
    lines.append(f"Manifest files: {len(manifest_rows)} | "
                 f"content cross check verifiable: "
                 f"{manifest_content.get('verifiable')}")
    lines.append(f"Content cross check consistent: "
                 f"{manifest_content.get('consistent')} | "
                 f"{manifest_content.get('detail', '')}")
    for row in manifest_rows:
        lines.append(f"  - {row.name} | sha256 match {row.sha256_match} "
                     f"| size match {row.size_match} "
                     f"| declared {row.declared_size} B "
                     f"| recomputed {row.recomputed_size} B")
        for issue in row.issues:
            lines.append(f"      * {issue}")
    lines.append("")
    lines.append("## UPSTREAM / 上游回复信终稿")
    lines.append(f"Step {upstream_summary.get('step')} available: "
                 f"{upstream_summary.get('available')}")
    lines.append(f"Path: {upstream_summary.get('path') or 'not available'}")
    lines.append(f"Detail: {upstream_summary.get('detail', '')}")
    lines.append(f"Reason: {upstream_summary.get('reason', '')}")
    cross = _as_mapping(upstream_summary.get("comment_id_cross_check"))
    lines.append(f"Comment id cross check verifiable: "
                 f"{cross.get('verifiable')}")
    lines.append(f"Matched comment ids: "
                 f"{', '.join(cross.get('matched_comment_ids', [])) or 'none'}")
    lines.append(f"Local-only comment ids: "
                 f"{', '.join(cross.get('local_only_comment_ids', [])) or 'none'}")
    lines.append(f"Upstream-only comment ids: "
                 f"{', '.join(cross.get('upstream_only_comment_ids', [])) or 'none'}")
    lines.append("")
    lines.append("## DISCLAIMERS / 边界声明")
    lines.append("1. 本程序没有替作者提交返修稿，也没有联网访问任何期刊系统。")
    lines.append("2. 提交记录字段由研究者录入；程序只做核对、归档与留痕。")
    lines.append("3. 一一对应核对只证明录入材料内部自洽，不代表期刊已受理。")
    lines.append("4. 最终决定由期刊与审稿人作出，程序不代为决定。")
    lines.append("5. 缺记录时相关字段如实记为 pending，不编造、不推断。")
    return lines


def render_receipt_markdown(bundle: Mapping[str, Any],
                             coverage: CoverageReport,
                             archive: ArchiveCheck,
                             manifest_rows: Sequence[ManifestCheck],
                             manifest_content: Mapping[str, Any],
                             commitment_check: Mapping[str, Any],
                             ledger: Sequence[Mapping[str, Any]],
                             ledger_check: Mapping[str, Any],
                             upstream_summary: Mapping[str, Any],
                             pdf_validation: Mapping[str, Any]) -> str:
    """渲染同名中文全文 .md，便于人工逐条复核回执内容。"""
    record: SubmissionRecord = bundle["submission"]
    sections: list[RevisedSection] = bundle["sections"]
    changes: list[ChangeEntry] = bundle["changes"]
    responses: list[ResponseEntry] = bundle["responses"]
    commitments: list[CommitmentItem] = bundle["commitments"]
    lines: list[str] = []
    lines.append("# 096 返修提交回执（Resubmission Receipt）")
    lines.append("")
    lines.append(f"> 本文件是 `{ARTIFACT_MAIN}` 的中文全文，二者内容同源。")
    lines.append("")
    lines.append("## 1. 归档声明")
    lines.append("")
    lines.append(f"- 离线声明标记：`{OFFLINE_TAG}`")
    lines.append(f"- {OFFLINE_STATEMENT}")
    lines.append(f"- {ARCHIVE_STATEMENT}")
    lines.append(f"- {PENDING_STATEMENT}")
    lines.append(f"- 数据来源：{bundle['data_origin']}；运行模式：{bundle['mode']}")
    lines.append(f"- 归档时间（UTC）：{bundle['generated_at']}")
    lines.append(f"- 归档指纹（SHA-256）：{bundle['fingerprint']}")
    lines.append(f"- 总体状态：{bundle['overall_state']}")
    lines.append("")
    lines.append("## 2. 提交记录")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["目标期刊", record.venue or "PENDING"],
         ["稿件内部编号", record.manuscript_id or "PENDING"],
         ["稿件编号", record.manuscript_number or "PENDING"],
         ["修订版本", record.version_raw or "PENDING"],
         ["提交时间", record.submitted_at or "PENDING"],
         ["返修稿定稿时间", record.manuscript_finalized_at or "PENDING"],
         ["回复信定稿时间", record.letter_finalized_at or "PENDING"],
         ["决定等待期限", record.decision_expected_at or "PENDING"],
         ["提交人", record.submitter or "PENDING"],
         ["提交状态", record.status],
         ["人工确认人", bundle.get("human_confirmed_by") or "PENDING"],
         ["人工确认时间", bundle.get("human_confirmed_at") or "PENDING"]],
    ))
    lines.append("## 3. 修订版与回复信一一对应核对")
    lines.append("")
    lines.append(f"- 正向核对（每条回应都能定位到返修稿）：{coverage.forward_ok}")
    lines.append(f"- 反向覆盖（每条实质修订都被回应解释）：{coverage.reverse_ok}")
    lines.append(f"- 一一对应（最大二部匹配覆盖全部双向）：{coverage.one_to_one}")
    lines.append(f"- 最大匹配规模：{coverage.matching_size}"
                 f"（回应 {len(responses)} 条，修订 {len(changes)} 条）")
    lines.append(f"- 未定位的回应条目："
                 f"{', '.join(coverage.unmatched_entry_ids) or '无'}")
    lines.append(f"- 未被覆盖的修订条目（反向差集）："
                 f"{', '.join(coverage.uncovered_change_ids) or '无'}")
    lines.append("")
    lines.append(io.markdown_table(
        ["回应编号", "意见编号", "声称的修改位置", "定位结果", "命中章节",
         "覆盖的修订条目", "相似度", "说明"],
        [[row.entry_id, row.comment_id, row.change_location,
          LOCATE_LABELS.get(row.locate_status, row.locate_status),
          row.located_section_id or "-",
          ", ".join(row.covered_change_ids) or "无",
          f"{row.matched_similarity:.4f}", row.detail]
         for row in coverage.rows],
    ))
    if coverage.matching_pairs:
        lines.append("最大二部匹配（回应 → 修订）：")
        lines.append("")
        for left, right in coverage.matching_pairs:
            lines.append(f"- {left} → {right}")
        lines.append("")
    lines.append("## 4. 返修稿章节与修订说明")
    lines.append("")
    lines.append(io.markdown_table(
        ["章节编号", "标题", "是否实质修改", "正文字数", "正文 SHA-256（前 16 位）"],
        [[section.section_id, section.title,
          "是" if section.revised else "否",
          len(section.body), sha256_text(section.body)[:16]]
         for section in sections],
    ))
    lines.append("")
    lines.append(io.markdown_table(
        ["修订编号", "所属章节", "锚点", "修订说明"],
        [[change.change_id, change.section_id, change.anchor, change.summary]
         for change in changes],
    ))
    lines.append("## 5. 承诺清单闭环")
    lines.append("")
    lines.append(io.markdown_table(
        ["承诺编号", "对应意见", "承诺陈述", "状态"],
        [[item.commitment_id, item.comment_id, item.statement,
          COMMITMENT_STATUS_LABELS.get(item.status, item.status)]
         for item in commitments],
    ))
    lines.append(f"- 承诺总数：{commitment_check.get('total', 0)}；"
                 f"已兑现：{commitment_check.get('fulfilled_total', 0)}；"
                 f"未兑现：{commitment_check.get('open_total', 0)}")
    lines.append(f"- 挂不上回复信的承诺："
                 f"{', '.join(commitment_check.get('dangling_ids', [])) or '无'}")
    lines.append(f"- 标为已兑现但无修订支撑的承诺："
                 f"{', '.join(commitment_check.get('unbacked_ids', [])) or '无'}")
    lines.append("")
    lines.append("## 6. 提交记录存档")
    lines.append("")
    lines.append(io.markdown_table(
        ["检查项", "结果"],
        [["存档状态", archive.status],
         ["版本号", archive.version],
         ["历史最高版本", archive.highest_prior_version],
         ["版本单调递增", archive.version_monotonic],
         ["稿件编号非空", archive.number_present],
         ["稿件编号唯一", archive.number_unique],
         ["稿件编号核对状态", archive.number_status],
         ["重复的稿件编号", ", ".join(archive.duplicate_numbers) or "无"],
         ["提交时间已登记", archive.submitted_at_present],
         ["不早于回复信定稿", archive.not_before_letter],
         ["不早于返修稿定稿", archive.not_before_manuscript],
         ["决定等待期限合法", archive.decision_window_ok],
         ["待补字段", ", ".join(archive.pending_fields) or "无"]],
    ))
    for issue in archive.issues:
        lines.append(f"- {issue}")
    lines.append("")
    lines.append("### 6.1 提交记录哈希链台账")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "类别", "版本", "稿件编号", "提交时间", "前序摘要", "本条摘要"],
        [[row.get("seq"), row.get("kind"), row.get("version"),
          row.get("manuscript_number") or "-", row.get("submitted_at") or "-",
          str(row.get("prev_hash", ""))[:12],
          str(row.get("record_sha256", ""))[:12]]
         for row in ledger],
    ))
    lines.append(f"- 台账长度：{ledger_check.get('length', 0)}；"
                 f"链头：{ledger_check.get('head_sha256', '')}；"
                 f"链自检一致：{ledger_check.get('consistent')}")
    lines.append("")
    lines.append("## 7. 文件清单独立复算")
    lines.append("")
    lines.append(io.markdown_table(
        ["文件", "登记 SHA-256（前 16 位）", "复算 SHA-256（前 16 位）",
         "摘要一致", "登记字节", "复算字节", "字节一致", "必交文件"],
        [[row.name, row.declared_sha256[:16] or "-",
          row.recomputed_sha256[:16] or "-",
          "是" if row.sha256_match else "否",
          row.declared_size, row.recomputed_size,
          "是" if row.size_match else "否",
          "是" if row.required_document else "否"]
         for row in manifest_rows],
    ))
    lines.append(f"- 清单内容与材料互相印证：{manifest_content.get('consistent')}"
                 f"（{manifest_content.get('detail', '')}）")
    lines.append(f"- 清单中定位不到锚点的修订："
                 f"{', '.join(manifest_content.get('missing_anchor_ids', [])) or '无'}")
    lines.append(f"- 清单中定位不到修改位置的回应："
                 f"{', '.join(manifest_content.get('missing_location_entry_ids', [])) or '无'}")
    lines.append("")
    lines.append("## 8. 上游回复信终稿")
    lines.append("")
    upstream_cross = _as_mapping(
        upstream_summary.get("comment_id_cross_check"))
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["上游步骤", upstream_summary.get("step")],
         ["可用", upstream_summary.get("available")],
         ["路径", upstream_summary.get("path") or "不可用"],
         ["说明", upstream_summary.get("detail") or "-"],
         ["不可用原因", upstream_summary.get("reason") or "-"],
         ["意见编号对照可执行", upstream_cross.get("verifiable")],
         ["双方共有的意见编号",
          ", ".join(upstream_cross.get("matched_comment_ids", [])) or "无"],
         ["仅本步出现的意见编号",
          ", ".join(upstream_cross.get("local_only_comment_ids", [])) or "无"],
         ["仅上游出现的意见编号",
          ", ".join(upstream_cross.get("upstream_only_comment_ids", [])) or "无"]],
    ))
    lines.append("")
    lines.append("## 9. PDF 字节级校验")
    lines.append("")
    lines.append(io.markdown_table(
        ["校验项", "结果"],
        [[key, value] for key, value in sorted(pdf_validation.items())
         if isinstance(value, bool)],
    ))
    lines.append("")
    lines.append("## 10. 边界声明")
    lines.append("")
    lines.append("1. 本程序未联网提交返修稿，未访问任何期刊投稿系统。")
    lines.append("2. 提交记录字段由研究者录入；程序只做核对、归档与留痕。")
    lines.append("3. 一一对应核对只证明录入材料内部自洽，不代表期刊已受理返修稿。")
    lines.append("4. 最终决定由期刊与审稿人作出，程序不代为决定、不代为承诺。")
    lines.append("5. 缺记录时相关字段如实记为 pending，不编造、不推断。")
    lines.append("6. 自检模式使用标注 SYNTHETIC 的材料，其产物不是科研证据。")
    lines.append("")
    return "\n".join(lines)


def correspondence_rows(coverage: CoverageReport) -> list[dict[str, Any]]:
    """修订—回复对应核对表（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for row in coverage.rows:
        rows.append({
            "entry_id": row.entry_id,
            "comment_id": row.comment_id,
            "change_location": row.change_location,
            "revision_ref": row.revision_ref,
            "locate_status": row.locate_status,
            "locate_label": LOCATE_LABELS.get(row.locate_status,
                                              row.locate_status),
            "located_section_id": row.located_section_id,
            "covered_change_ids": "; ".join(row.covered_change_ids),
            "covered_total": len(row.covered_change_ids),
            "matched_similarity": f"{row.matched_similarity:.4f}",
            "detail": row.detail,
        })
    return rows


def archive_rows(record: SubmissionRecord,
                 priors: Sequence[PriorSubmission],
                 ledger: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """提交记录存档表（CSV 明细）：历史提交 + 本次返修提交。"""
    rows: list[dict[str, Any]] = []
    for prior in priors:
        rows.append({
            "kind": "prior_submission",
            "version": prior.version,
            "manuscript_number": prior.manuscript_number,
            "submitted_at": prior.submitted_at,
            "record_sha256": "",
            "note": prior.note,
        })
    rows.append({
        "kind": "resubmission",
        "version": record.version,
        "manuscript_number": record.manuscript_number,
        "submitted_at": record.submitted_at,
        "record_sha256": "",
        "note": record.notes,
    })
    for index, row in enumerate(rows):
        chain_row = ledger[index] if index < len(ledger) else {}
        row["record_sha256"] = _as_text(chain_row.get("record_sha256"))
        row["prev_hash"] = _as_text(chain_row.get("prev_hash"))
    return rows


def manifest_rows_for_csv(rows: Sequence[ManifestCheck]) -> list[dict[str, Any]]:
    """文件清单复算表（CSV 明细）。"""
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append({
            "name": row.name,
            "declared_sha256": row.declared_sha256,
            "recomputed_sha256": row.recomputed_sha256,
            "sha256_match": "1" if row.sha256_match else "0",
            "declared_size": row.declared_size,
            "recomputed_size": row.recomputed_size,
            "size_match": "1" if row.size_match else "0",
            "required_document": "1" if row.required_document else "0",
            "issues": "; ".join(row.issues),
        })
    return out


def render_receipt_json(bundle: Mapping[str, Any],
                         coverage: CoverageReport,
                         archive: ArchiveCheck,
                         manifest_rows: Sequence[ManifestCheck],
                         manifest_content: Mapping[str, Any],
                         commitment_check: Mapping[str, Any],
                         ledger: Sequence[Mapping[str, Any]],
                         ledger_check: Mapping[str, Any],
                         upstream_summary: Mapping[str, Any],
                         pdf_validation: Mapping[str, Any]) -> dict[str, Any]:
    """结构化回执（JSON 载荷）。"""
    payload: dict[str, Any] = {
        "step": STEP_NUM,
        "slug": SLUG,
        "overall_state": bundle["overall_state"],
        "submission": bundle["submission"].to_dict(),
        "prior_submissions": [item.to_dict() for item in bundle["priors"]],
        "revised_sections": [item.to_dict() for item in bundle["sections"]],
        "change_entries": [item.to_dict() for item in bundle["changes"]],
        "response_entries": [item.to_dict() for item in bundle["responses"]],
        "commitments": [item.to_dict() for item in bundle["commitments"]],
        "file_manifest": [item.to_dict() for item in bundle["files"]],
        "coverage": coverage.to_dict(),
        "commitment_check": dict(commitment_check),
        "archive": archive.to_dict(),
        "archive_ledger": [dict(item) for item in ledger],
        "archive_ledger_check": dict(ledger_check),
        "manifest_check": [row.to_dict() for row in manifest_rows],
        "manifest_content_check": dict(manifest_content),
        "upstream": dict(upstream_summary),
        "upstream_comment_id_cross_check": _as_mapping(
            upstream_summary.get("comment_id_cross_check")),
        "pdf_validation": dict(pdf_validation),
        "human_gate_state": bundle["human_gate_state"],
        "human_confirmed_by": bundle.get("human_confirmed_by", ""),
        "human_confirmed_at": bundle.get("human_confirmed_at", ""),
        "human_note": bundle.get("human_note", ""),
        "data_origin": bundle["data_origin"],
        "mode": bundle["mode"],
        "generated_at": bundle["generated_at"],
        "fingerprint": bundle["fingerprint"],
        "offline_tag": OFFLINE_TAG,
        "disclaimers": [
            OFFLINE_STATEMENT,
            ARCHIVE_STATEMENT,
            PENDING_STATEMENT,
            "一一对应核对只证明录入材料内部自洽，不代表期刊已受理返修稿。",
            "最终决定由期刊与审稿人作出，程序只等待、只登记，不代为决定。",
            "稿件编号、提交时间与版本号由研究者录入，程序不代填、不推断。",
        ],
    }
    return payload


def render_verification_payload(bundle: Mapping[str, Any],
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "overall_state": bundle["overall_state"],
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "requires_human": True,
        "human_gate_state": bundle["human_gate_state"],
        "offline": True,
        "offline_tag": OFFLINE_TAG,
        "note": (
            "本步只做返修稿与回复信的对应核对与提交记录归档：没有联网、"
            "没有代替作者提交、没有编造稿件编号或提交时间；所有结论均可由"
            "本文件与产物复算得到，最终决定仍属期刊流程。"),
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
    """读取录入的返修提交材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读 095 回复信终稿产物（可选）；缺失不算失败，如实记 available=false。"""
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
            "comment_ids": [],
        }
    names: list[str] = []
    digest = ""
    detail = ""
    try:
        base = view.path
        if base.is_file():
            files = [base]
            names = [base.name]
            digest = io.sha256_file(base)
            detail = f"单文件上游，{base.stat().st_size} 字节"
        else:
            files = [path for path in base.rglob("*")
                     if path.is_file() and not path.name.startswith(".")]
            names = sorted(
                path.relative_to(base).as_posix() for path in files)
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
        "comment_ids": _extract_upstream_comment_ids(view.path),
    }


def _extract_upstream_comment_ids(path: Any) -> list[str]:
    """从上游回复信终稿中抽出出现过的意见编号（供交叉核对用）。"""
    try:
        target = _Path(path)
        if target.is_dir():
            candidates = sorted(p for p in target.glob("*.md") if p.is_file())
            if not candidates:
                return []
            target = candidates[0]
        text = target.read_text(encoding=io.ENCODING)
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    return extract_comment_ids(text)


# ---------------------------------------------------------------------------
# 14. 组装回执
# ---------------------------------------------------------------------------


def build_bundle(parsed: Mapping[str, Any], *,
                 upstream: Mapping[str, Any] | None = None,
                 generated_at: str = "",
                 mode: str = "real",
                 data_origin: str = DATA_ORIGIN_REAL) -> dict[str, Any]:
    """把解析结果装配成回执结论集合（全部计算在此完成）。"""
    sections: list[RevisedSection] = list(parsed["sections"])
    changes: list[ChangeEntry] = list(parsed["changes"])
    responses: list[ResponseEntry] = list(parsed["responses"])
    commitments: list[CommitmentItem] = list(parsed["commitments"])
    files: list[FileEntry] = list(parsed["files"])
    record: SubmissionRecord = parsed["submission"]
    priors: list[PriorSubmission] = list(parsed["priors"])

    coverage = build_correspondence(responses, sections, changes)
    commitment_check = check_commitment_links(commitments, responses, coverage)
    archive = check_submission_archive(record, priors)
    ledger = build_archive_ledger(record, priors)
    ledger_check = verify_archive_ledger(ledger)
    manifest = check_file_manifest(files)
    manifest_content = check_manifest_against_content(files, sections, changes,
                                                      responses)
    upstream_info = dict(upstream or {})
    upstream_cross = cross_check_upstream_comment_ids(responses, upstream_info)
    upstream_info["comment_id_cross_check"] = upstream_cross

    if archive.status == STATUS_INVALID or not coverage.forward_ok or \
            not coverage.reverse_ok:
        overall_state = STATUS_INVALID
    elif archive.status == STATUS_PENDING or not manifest_content["consistent"] \
            or commitment_check["dangling_total"] > 0:
        overall_state = STATUS_PENDING
    else:
        overall_state = STATUS_COMPLETE

    human_by = _as_text(parsed.get("human_confirmed_by"))
    human_at = _as_text(parsed.get("human_confirmed_at"))
    gate = HUMAN_CONFIRMED if (human_by and human_at) else HUMAN_AWAITING

    bundle: dict[str, Any] = {
        "sections": sections,
        "changes": changes,
        "responses": responses,
        "commitments": commitments,
        "files": files,
        "submission": record,
        "priors": priors,
        "coverage": coverage,
        "commitment_check": commitment_check,
        "archive": archive,
        "ledger": ledger,
        "ledger_check": ledger_check,
        "manifest": manifest,
        "manifest_content": manifest_content,
        "upstream": upstream_info,
        "upstream_cross_check": upstream_cross,
        "generated_at": generated_at or io.utc_now_iso(),
        "mode": mode,
        "data_origin": data_origin,
        "overall_state": overall_state,
        "human_gate_state": gate,
        "human_confirmed_by": human_by,
        "human_confirmed_at": human_at,
        "human_note": _as_text(parsed.get("human_note")),
    }
    bundle["fingerprint"] = sha256_obj({
        "submission": record.to_dict(),
        "priors": [item.to_dict() for item in priors],
        "sections": [item.to_dict() for item in sections],
        "changes": [item.to_dict() for item in changes],
        "responses": [item.to_dict() for item in responses],
        "commitments": [item.to_dict() for item in commitments],
        "files": [item.to_dict() for item in files],
        "coverage": coverage.to_dict(),
        "archive": archive.to_dict(),
        "manifest": [row.to_dict() for row in manifest],
        "overall_state": overall_state,
    })
    return bundle


# ---------------------------------------------------------------------------
# 15. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。

    比较在原始值上进行；落盘前把不可 JSON 序列化的值折成可读字符串，
    保证自测记录能直接写进 JSON 产物。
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
    manuscript_body = (
        "3.1 Method and control condition\n"
        "We added the control condition description and the make-up protocol.\n"
        "3.2 Results and reading consistency\n"
        "We re-checked each reading point by point and stated the discrepancy.\n"
        "4.1 Discussion and boundary statement\n"
        "We added the boundary statement for the restricted condition range.\n"
    )
    letter_body = (
        "Response letter SYN-FINAL-1\n"
        "Comment C-01 -> section 3.1, control condition added.\n"
        "Comment C-02 -> section 3.2, reading consistency re-checked.\n"
        "Comment C-03 -> section 4.1, boundary statement added.\n"
    )
    supplement_body = (
        "Supplementary SYN-SUP-A\n"
        "Supplementary record for the synthetic control condition make-up run.\n"
    )
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "revised_manuscript": {
            "sections": [
                {"section_id": "3.1", "title": "Method and control condition",
                 "body": manuscript_body.split("3.2 Results")[0].strip(),
                 "revised": True},
                {"section_id": "3.2", "title": "Results and reading consistency",
                 "body": "We re-checked each reading point by point.",
                 "revised": True},
                {"section_id": "4.1", "title": "Discussion and boundary",
                 "body": "We added the boundary statement.",
                 "revised": True},
            ],
            "change_log": [
                {"change_id": "CH-01", "section_id": "3.1",
                 "anchor": "control condition",
                 "summary": "Added the control condition description."},
                {"change_id": "CH-02", "section_id": "3.2",
                 "anchor": "reading consistency",
                 "summary": "Re-checked each reading point by point."},
                {"change_id": "CH-03", "section_id": "4.1",
                 "anchor": "boundary statement",
                 "summary": "Added the boundary statement."},
            ],
        },
        "response_letter_entries": [
            {"entry_id": "RL-01", "comment_id": "C-01",
             "response_text": "We thank the reviewer; the control condition "
                              "has been added in section 3.1.",
             "change_location": "3.1", "revision_ref": "CH-01"},
            {"entry_id": "RL-02", "comment_id": "C-02",
             "response_text": "We thank the reviewer; readings were re-checked "
                              "in section 3.2.",
             "change_location": "3.2", "revision_ref": "CH-02"},
            {"entry_id": "RL-03", "comment_id": "C-03",
             "response_text": "We thank the reviewer; the boundary statement "
                              "was added in section 4.1.",
             "change_location": "4.1", "revision_ref": "CH-03"},
        ],
        "commitments": [
            {"commitment_id": "CM-C-01-001", "comment_id": "C-01",
             "statement": "Synthetic commitment one: state the control "
                          "condition make-up protocol.",
             "status": COMMITMENT_FULFILLED},
        ],
        "file_manifest": [
            {"name": "manuscript_revised.md",
             "sha256": sha256_text(manuscript_body),
             "size_bytes": len(manuscript_body.encode("utf-8")),
             "content": manuscript_body,
             "role": "revised_manuscript"},
            {"name": "response_letter_final.md",
             "sha256": sha256_text(letter_body),
             "size_bytes": len(letter_body.encode("utf-8")),
             "content": letter_body,
             "role": "response_letter"},
            {"name": "supplements/SUP-A.md",
             "sha256": sha256_text(supplement_body),
             "size_bytes": len(supplement_body.encode("utf-8")),
             "content": supplement_body,
             "role": "supplementary"},
        ],
        "submission": {
            "venue": "Synthetic Journal of Review Replies",
            "manuscript_id": "SYN-MID-0096",
            "manuscript_number": "SJR-2026-0042",
            "version": "v2",
            "submitted_at": "2026-11-16T10:30:00+08:00",
            "manuscript_finalized_at": "2026-11-15T20:00:00+08:00",
            "letter_finalized_at": "2026-11-16T09:00:00+08:00",
            "status": SUBMISSION_SUBMITTED,
            "submitter": "Synth Author A",
            "decision_expected_at": "2026-12-15T23:59:00+08:00",
            "notes": "Synthetic resubmission record.",
        },
        "prior_submissions": [
            {"version": "v1", "manuscript_number": "SJR-2026-0031",
             "submitted_at": "2026-05-01T09:00:00+08:00",
             "note": "Synthetic first-round submission."},
        ],
        "human_confirmation": {
            "confirmed_by": "Synth Author A",
            "confirmed_at": "2026-11-16T10:40:00+08:00",
            "note": "Synthetic confirmation: the submitter verified the "
                    "upload screen of the venue system.",
        },
        "upstream_note": "The final response letter produced by step 095 is "
                         "read when available; its absence is recorded rather "
                         "than substituted.",
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、时间戳解析、修改位置四级定位、
    一一对应与反向覆盖的正反分支、提交记录存档（版本回退、编号重复、时间
    倒置、pending）、文件清单独立复算、承诺挂接、哈希链复算、数据模型往返、
    PDF 字节结构与 xref 偏移自校验（含负例）。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本与相似度内核（已知参考值） ----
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
    cases.append(_case("normalize_title_strips_punctuation",
                       normalize_title("3.1 Method: control"), "3 1 method control"))
    cases.append(_case("compact_text_removes_spaces",
                       compact_text("SYN-MID-0096"), "synmid0096"))
    cases.append(_case("token_jaccard_identical",
                       _round(token_jaccard("control condition",
                                            "control condition")), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       _round(token_jaccard("alpha", "omega")), 0.0))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("as_bool_true_text", _as_bool("yes"), True))
    cases.append(_case("as_bool_false_text", _as_bool("no"), False))
    cases.append(_case("as_bool_default", _as_bool("unknown", default=True), True))
    cases.append(_case("as_int_from_text", _as_int(" 42 "), 42))
    cases.append(_case("as_int_bad_text", _as_int("4x2", default=-1), -1))
    cases.append(_case("as_text_list_from_string",
                       _as_text_list("a, b ,c"), ["a", "b", "c"]))
    cases.append(_case("format_duration_known",
                       format_duration(3661), "1 小时 1 分 1 秒"))
    cases.append(_case("format_duration_zero", format_duration(0), "0 秒"))
    cases.append(_case("extract_comment_ids_known",
                       extract_comment_ids("C-01 and C-02 and C-01"),
                       ["C-01", "C-02"]))
    cases.append(_case("parse_version_with_prefix", parse_version("v12"), 12))
    cases.append(_case("parse_version_bare", parse_version("3"), 3))
    cases.append(_expect_raises("parse_version_bad_raises", ArchiveRecordError,
                                lambda: parse_version("draft")))
    cases.append(_expect_raises("parse_version_empty_raises", ArchiveRecordError,
                                lambda: parse_version("")))

    # ---- B. 时间戳解析 ----
    parsed = parse_timestamp("2026-11-16T10:30:00+08:00")
    cases.append(_case("timestamp_hour", parsed.hour, 10))
    cases.append(_case("timestamp_offset_hours",
                       int(parsed.utcoffset().total_seconds() // 3600), 8))
    cases.append(_case("timestamp_zulu_is_utc",
                       parse_timestamp("2026-11-16T02:30:00Z").tzinfo,
                       timezone.utc))
    cases.append(_case("timestamp_date_only",
                       parse_timestamp("2026-11-16").hour, 0))
    cases.append(_case("timestamp_naive_is_naive",
                       parse_timestamp("2026-11-16 10:30:00").tzinfo, None))
    cases.append(_case("timestamp_minute_precision",
                       parse_timestamp("2026-11-16T10:30").minute, 30))
    cases.append(_case("timestamp_to_utc_shifts",
                       to_utc(parse_timestamp(
                           "2026-11-16T10:30:00+08:00")).hour, 2))
    cases.append(_expect_raises(
        "timestamp_invalid_raises", ValueError,
        lambda: parse_timestamp("2026/11/16")))
    cases.append(_expect_raises(
        "timestamp_empty_raises", ValueError,
        lambda: parse_timestamp("")))
    cases.append(_expect_raises(
        "timestamp_bad_day_raises", ValueError,
        lambda: parse_timestamp("2026-02-30")))

    # ---- C. 输入解析与数据模型往返 ----
    material = _selftest_material()
    parsed_input = parse_input(material)
    record = parsed_input["submission"]
    cases.append(_case("parse_section_count", len(parsed_input["sections"]), 3))
    cases.append(_case("parse_change_count", len(parsed_input["changes"]), 3))
    cases.append(_case("parse_response_count", len(parsed_input["responses"]), 3))
    cases.append(_case("parse_commitment_count",
                       len(parsed_input["commitments"]), 1))
    cases.append(_case("parse_file_count", len(parsed_input["files"]), 3))
    cases.append(_case("parse_prior_count", len(parsed_input["priors"]), 1))
    cases.append(_case("parse_synthetic_flag", parsed_input["synthetic"], True))
    cases.append(_case("parse_notice_kept",
                       parsed_input["notice"], SELFTEST_NOTICE))
    cases.append(_case("section_roundtrip", RevisedSection.from_dict(
        parsed_input["sections"][0].to_dict()).to_dict(),
        parsed_input["sections"][0].to_dict()))
    cases.append(_case("change_roundtrip", ChangeEntry.from_dict(
        parsed_input["changes"][0].to_dict()).to_dict(),
        parsed_input["changes"][0].to_dict()))
    cases.append(_case("response_roundtrip", ResponseEntry.from_dict(
        parsed_input["responses"][0].to_dict()).to_dict(),
        parsed_input["responses"][0].to_dict()))
    cases.append(_case("commitment_roundtrip", CommitmentItem.from_dict(
        parsed_input["commitments"][0].to_dict()).to_dict(),
        parsed_input["commitments"][0].to_dict()))
    cases.append(_case("file_roundtrip", FileEntry.from_dict(
        parsed_input["files"][0].to_dict()).to_dict(),
        parsed_input["files"][0].to_dict()))
    cases.append(_case("submission_roundtrip", SubmissionRecord.from_dict(
        record.to_dict()).to_dict(), record.to_dict()))
    cases.append(_case("prior_roundtrip", PriorSubmission.from_dict(
        parsed_input["priors"][0].to_dict()).to_dict(),
        parsed_input["priors"][0].to_dict()))
    cases.append(_case("file_hash_format_ok",
                       parsed_input["files"][0].hash_format_ok(), True))
    cases.append(_case("submission_is_submitted", record.is_submitted(), True))

    # ---- D. 修改位置定位：四级判定 ----
    sections = parsed_input["sections"]
    changes = parsed_input["changes"]
    full_text = manuscript_full_text(sections)
    hit_id = locate_revision_anchor("3.1", sections, changes, full_text)
    cases.append(_case("locate_by_section_id", hit_id[0], LOCATE_SECTION_ID))
    cases.append(_case("locate_by_section_id_section", hit_id[1], "3.1"))
    cases.append(_case("locate_by_section_id_covered", hit_id[2], ["CH-01"]))
    cases.append(_case("locate_by_section_id_similarity", hit_id[3], 1.0))
    hit_title = locate_revision_anchor(
        "Results and reading consistency", sections, changes, full_text)
    cases.append(_case("locate_by_section_title", hit_title[0],
                       LOCATE_SECTION_TITLE))
    cases.append(_case("locate_by_section_title_section", hit_title[1], "3.2"))
    hit_anchor = locate_revision_anchor(
        "boundary statement", sections, changes, full_text)
    cases.append(_case("locate_by_change_anchor", hit_anchor[0],
                       LOCATE_CHANGE_ANCHOR))
    cases.append(_case("locate_by_change_anchor_covered", hit_anchor[2],
                       ["CH-03"]))
    hit_text = locate_revision_anchor(
        "We added the boundary statement.", sections, changes, full_text)
    cases.append(_case("locate_by_manuscript_text", hit_text[0],
                       LOCATE_MANUSCRIPT_TEXT))
    miss = locate_revision_anchor("9.9 nowhere", sections, changes, full_text)
    cases.append(_case("locate_miss_status", miss[0], LOCATE_UNMATCHED))
    cases.append(_case("locate_miss_covered_empty", miss[2], []))
    empty_loc = locate_revision_anchor("", sections, changes, full_text)
    cases.append(_case("locate_empty_status", empty_loc[0], LOCATE_EMPTY))

    # ---- E. 一一对应与反向覆盖：正常分支 ----
    coverage = build_correspondence(parsed_input["responses"], sections, changes)
    cases.append(_case("coverage_forward_ok", coverage.forward_ok, True))
    cases.append(_case("coverage_reverse_ok", coverage.reverse_ok, True))
    cases.append(_case("coverage_one_to_one", coverage.one_to_one, True))
    cases.append(_case("coverage_unmatched_empty", coverage.unmatched_entry_ids,
                       []))
    cases.append(_case("coverage_uncovered_empty",
                       coverage.uncovered_change_ids, []))
    cases.append(_case("coverage_matching_size", coverage.matching_size, 3))
    cases.append(_case("coverage_pairs_sorted",
                       [pair[0] for pair in coverage.matching_pairs],
                       ["RL-01", "RL-02", "RL-03"]))
    cases.append(_case("coverage_row_count", len(coverage.rows), 3))
    cases.append(_case("coverage_row_covered", coverage.rows[0].covered_change_ids,
                       ["CH-01"]))
    cases.append(_case("coverage_row_section", coverage.rows[0].located_section_id,
                       "3.1"))
    cases.append(_case("coverage_roundtrip", CoverageReport.from_dict(
        coverage.to_dict()).to_dict(), coverage.to_dict()))

    # ---- F. 一一对应与反向覆盖：定位失败 / 反向未覆盖 ----
    broken_input = _deep_copy(material)
    broken_input["response_letter_entries"][0]["change_location"] = "9.9 absent"
    broken_input["response_letter_entries"][0]["revision_ref"] = ""
    broken_parsed = parse_input(broken_input)
    broken_coverage = build_correspondence(
        broken_parsed["responses"], broken_parsed["sections"],
        broken_parsed["changes"])
    cases.append(_case("coverage_broken_forward_false",
                       broken_coverage.forward_ok, False))
    cases.append(_case("coverage_broken_reverse_false",
                       broken_coverage.reverse_ok, False))
    cases.append(_case("coverage_broken_unmatched",
                       broken_coverage.unmatched_entry_ids, ["RL-01"]))
    cases.append(_case("coverage_broken_uncovered_includes_ch01",
                       "CH-01" in broken_coverage.uncovered_change_ids, True))
    cases.append(_case("coverage_broken_one_to_one_false",
                       broken_coverage.one_to_one, False))
    cases.append(_case("coverage_broken_issue_recorded",
                       len(broken_coverage.issues) >= 1, True))

    dangling_ref_input = _deep_copy(material)
    dangling_ref_input["response_letter_entries"][0]["revision_ref"] = "CH-99"
    dangling_ref_parsed = parse_input(dangling_ref_input)
    dangling_ref_coverage = build_correspondence(
        dangling_ref_parsed["responses"], dangling_ref_parsed["sections"],
        dangling_ref_parsed["changes"])
    cases.append(_case("coverage_dangling_ref_unmatched",
                       dangling_ref_coverage.unmatched_entry_ids, ["RL-01"]))
    cases.append(_case("coverage_dangling_ref_forward_false",
                       dangling_ref_coverage.forward_ok, False))

    uncovered_input = _deep_copy(material)
    uncovered_input["revised_manuscript"]["change_log"].append(
        {"change_id": "CH-04", "section_id": "3.2",
         "anchor": "additional recomputation",
         "summary": "A substantive change with no matching response."})
    uncovered_parsed = parse_input(uncovered_input)
    uncovered_coverage = build_correspondence(
        uncovered_parsed["responses"], uncovered_parsed["sections"],
        uncovered_parsed["changes"])
    cases.append(_case("coverage_reverse_gap_detected",
                       uncovered_coverage.uncovered_change_ids, ["CH-04"]))
    cases.append(_case("coverage_reverse_gap_forward_true",
                       uncovered_coverage.forward_ok, True))
    cases.append(_case("coverage_reverse_gap_reverse_false",
                       uncovered_coverage.reverse_ok, False))
    cases.append(_case("coverage_reverse_gap_one_to_one_false",
                       uncovered_coverage.one_to_one, False))

    # ---- G. 提交记录存档：版本回退 / 编号重复 / 时间倒置 / pending ----
    archive_ok = check_submission_archive(record, parsed_input["priors"])
    cases.append(_case("archive_status_ok", archive_ok.status, STATUS_OK))
    cases.append(_case("archive_version_monotonic",
                       archive_ok.version_monotonic, True))
    cases.append(_case("archive_highest_prior", archive_ok.highest_prior_version, 1))
    cases.append(_case("archive_number_unique", archive_ok.number_unique, True))
    cases.append(_case("archive_number_status_ok", archive_ok.number_status,
                       STATUS_OK))
    cases.append(_case("archive_not_before_letter",
                       archive_ok.not_before_letter, True))
    cases.append(_case("archive_not_before_manuscript",
                       archive_ok.not_before_manuscript, True))
    cases.append(_case("archive_decision_window_ok",
                       archive_ok.decision_window_ok, True))
    cases.append(_case("archive_pending_empty", archive_ok.pending_fields, []))

    rollback_input = _deep_copy(material)
    rollback_input["submission"]["version"] = "v1"
    rollback_record = parse_input(rollback_input)["submission"]
    rollback_archive = check_submission_archive(rollback_record,
                                                parsed_input["priors"])
    cases.append(_case("archive_version_rollback_detected",
                       rollback_archive.version_monotonic, False))
    cases.append(_case("archive_version_rollback_status",
                       rollback_archive.status, STATUS_INVALID))
    cases.append(_case("archive_version_rollback_issue",
                       any("回退" in issue
                           for issue in rollback_archive.issues), True))

    duplicate_input = _deep_copy(material)
    duplicate_input["submission"]["manuscript_number"] = "SJR-2026-0031"
    duplicate_record = parse_input(duplicate_input)["submission"]
    duplicate_archive = check_submission_archive(duplicate_record,
                                                  parsed_input["priors"])
    cases.append(_case("archive_duplicate_number_detected",
                       duplicate_archive.duplicate_numbers, ["SJR-2026-0031"]))
    cases.append(_case("archive_duplicate_number_unique_false",
                       duplicate_archive.number_unique, False))
    cases.append(_case("archive_duplicate_number_status",
                       duplicate_archive.number_status, STATUS_INVALID))
    cases.append(_case("archive_duplicate_number_status",
                       duplicate_archive.status, STATUS_INVALID))
    missing_number_input = _deep_copy(material)
    missing_number_input["submission"]["manuscript_number"] = ""
    missing_number_archive = check_submission_archive(
        parse_input(missing_number_input)["submission"],
        parsed_input["priors"])
    cases.append(_case("archive_missing_number_status",
                       missing_number_archive.number_status, STATUS_MISSING))
    cases.append(_case("archive_missing_number_pending",
                       "manuscript_number"
                       in missing_number_archive.pending_fields, True))
    bad_charset_input = _deep_copy(material)
    bad_charset_input["submission"]["manuscript_number"] = "SJR 2026 #1"
    bad_charset_archive = check_submission_archive(
        parse_input(bad_charset_input)["submission"],
        parsed_input["priors"])
    cases.append(_case("archive_bad_charset_status",
                       bad_charset_archive.number_status, STATUS_INVALID))

    inverted_input = _deep_copy(material)
    inverted_input["submission"]["submitted_at"] = (
        "2026-11-16T08:00:00+08:00")
    inverted_record = parse_input(inverted_input)["submission"]
    inverted_archive = check_submission_archive(inverted_record,
                                                parsed_input["priors"])
    cases.append(_case("archive_inverted_not_before_letter",
                       inverted_archive.not_before_letter, False))
    cases.append(_case("archive_inverted_status",
                       inverted_archive.status, STATUS_INVALID))

    pending_input = _deep_copy(material)
    pending_input["submission"]["submitted_at"] = ""
    pending_record = parse_input(pending_input)["submission"]
    pending_archive = check_submission_archive(pending_record,
                                               parsed_input["priors"])
    cases.append(_case("archive_pending_status", pending_archive.status,
                       STATUS_PENDING))
    cases.append(_case("archive_pending_field_listed",
                       "submitted_at" in pending_archive.pending_fields, True))
    cases.append(_case("archive_pending_submitted_present",
                       pending_archive.submitted_at_present, False))

    # ---- H. 承诺挂接 ----
    commitment_check = check_commitment_links(parsed_input["commitments"],
                                              parsed_input["responses"],
                                              coverage)
    cases.append(_case("commitment_total", commitment_check["total"], 1))
    cases.append(_case("commitment_fulfilled", commitment_check["fulfilled_total"],
                       1))
    cases.append(_case("commitment_open", commitment_check["open_total"], 0))
    cases.append(_case("commitment_dangling_empty",
                       commitment_check["dangling_ids"], []))
    dangling_commitment = _deep_copy(material)
    dangling_commitment["commitments"][0]["comment_id"] = "C-99"
    dangling_commitment_parsed = parse_input(dangling_commitment)
    dangling_commitment_coverage = build_correspondence(
        dangling_commitment_parsed["responses"],
        dangling_commitment_parsed["sections"],
        dangling_commitment_parsed["changes"])
    dangling_commitment_check = check_commitment_links(
        dangling_commitment_parsed["commitments"],
        dangling_commitment_parsed["responses"],
        dangling_commitment_coverage)
    cases.append(_case("commitment_dangling_detected",
                       dangling_commitment_check["dangling_ids"],
                       ["CM-C-01-001"]))
    cases.append(_case("commitment_dangling_total",
                       dangling_commitment_check["dangling_total"], 1))

    # ---- I. 文件清单独立复算 ----
    manifest_rows = check_file_manifest(parsed_input["files"])
    cases.append(_case("manifest_row_count", len(manifest_rows), 3))
    cases.append(_case("manifest_sha256_all_match",
                       all(row.sha256_match for row in manifest_rows), True))
    cases.append(_case("manifest_size_all_match",
                       all(row.size_match for row in manifest_rows), True))
    cases.append(_case("manifest_required_flag",
                       manifest_rows[0].required_document, True))
    tampered_input = _deep_copy(material)
    tampered_input["file_manifest"][0]["sha256"] = "0" * 64
    tampered_rows = check_file_manifest(parse_input(tampered_input)["files"])
    cases.append(_case("manifest_tampered_detected",
                       tampered_rows[0].sha256_match, False))
    cases.append(_case("manifest_tampered_issue",
                       len(tampered_rows[0].issues) >= 1, True))
    tampered_size = _deep_copy(material)
    tampered_size["file_manifest"][0]["size_bytes"] = 999999
    tampered_size_rows = check_file_manifest(
        parse_input(tampered_size)["files"])
    cases.append(_case("manifest_size_tampered_detected",
                       tampered_size_rows[0].size_match, False))
    content_check = check_manifest_against_content(
        parsed_input["files"], sections, changes, parsed_input["responses"])
    cases.append(_case("manifest_content_verifiable",
                       content_check["verifiable"], True))
    cases.append(_case("manifest_content_consistent",
                       content_check["consistent"], True))
    cases.append(_case("manifest_content_missing_anchor_empty",
                       content_check["missing_anchor_ids"], []))
    cases.append(_case("manifest_content_missing_location_empty",
                       content_check["missing_location_entry_ids"], []))

    # ---- J. 哈希链台账 ----
    ledger = build_archive_ledger(record, parsed_input["priors"])
    ledger_check = verify_archive_ledger(ledger)
    cases.append(_case("ledger_length", len(ledger), 2))
    cases.append(_case("ledger_chain_consistent", ledger_check["consistent"],
                       True))
    cases.append(_case("ledger_mismatched_empty",
                       ledger_check["mismatched_seqs"], []))
    cases.append(_case("ledger_head_length",
                       len(ledger_check["head_sha256"]), 64))
    cases.append(_case("ledger_first_prev_is_zero",
                       ledger[0]["prev_hash"], "0" * 64))
    cases.append(_case("ledger_second_prev_matches_first",
                       ledger[1]["prev_hash"], ledger[0]["record_sha256"]))
    tampered_ledger = _deep_copy(ledger)
    tampered_ledger[0]["manuscript_number"] = "SJR-TAMPERED"
    cases.append(_case("ledger_detects_tampering",
                       verify_archive_ledger(tampered_ledger)["consistent"],
                       False))

    # ---- K. 回执组装与总体状态 ----
    bundle = build_bundle(parsed_input, upstream={
        "step": 95, "available": True, "path": "095_response_letter_final/outputs",
        "file_names": ["095_response_final.md"]},
        generated_at="2026-11-16T11:00:00+00:00",
        mode="selftest", data_origin=DATA_ORIGIN_SELFTEST)
    cases.append(_case("bundle_overall_complete",
                       bundle["overall_state"], STATUS_COMPLETE))
    cases.append(_case("bundle_fingerprint_length", len(bundle["fingerprint"]),
                       64))
    cases.append(_case("bundle_human_gate_confirmed",
                       bundle["human_gate_state"], HUMAN_CONFIRMED))
    pending_bundle_input = _deep_copy(material)
    pending_bundle_input["submission"]["submitted_at"] = ""
    pending_bundle = build_bundle(parse_input(pending_bundle_input))
    cases.append(_case("bundle_pending_when_no_submission",
                       pending_bundle["overall_state"], STATUS_PENDING))
    invalid_bundle_input = _deep_copy(material)
    invalid_bundle_input["submission"]["version"] = "v1"
    invalid_bundle = build_bundle(parse_input(invalid_bundle_input))
    cases.append(_case("bundle_invalid_on_version_rollback",
                       invalid_bundle["overall_state"], STATUS_INVALID))
    missing_bundle_input = _deep_copy(material)
    missing_bundle_input["response_letter_entries"][0]["change_location"] = (
        "9.9 absent")
    missing_bundle_input["response_letter_entries"][0]["revision_ref"] = ""
    missing_bundle = build_bundle(parse_input(missing_bundle_input))
    cases.append(_case("bundle_invalid_on_unlocated_response",
                       missing_bundle["overall_state"], STATUS_INVALID))

    # ---- L. PDF 字节结构与 xref 偏移 ----
    lines = receipt_logical_lines(
        bundle, bundle["coverage"], bundle["archive"], bundle["manifest"],
        bundle["manifest_content"], bundle["commitment_check"],
        bundle["upstream"], bundle["ledger_check"])
    document = build_pdf_document(
        lines, title="Resubmission receipt SYN-MID-0096",
        author="Synth Author A", creation_date="2026-11-16T11:00:00+00:00")
    validation = validate_pdf_bytes(document.payload)
    cases.append(_case("pdf_header_ok",
                       document.payload.startswith(b"%PDF-1.4"), True))
    cases.append(_case("pdf_eof_ok",
                       document.payload.rstrip().endswith(b"%%EOF"), True))
    cases.append(_case("pdf_has_xref", b"\nxref\n" in document.payload, True))
    cases.append(_case("pdf_has_catalog",
                       b"/Type /Catalog" in document.payload, True))
    cases.append(_case("pdf_has_pages",
                       b"/Type /Pages" in document.payload, True))
    cases.append(_case("pdf_has_page_object",
                       b"/Type /Page " in document.payload, True))
    cases.append(_case("pdf_has_font",
                       b"/BaseFont /Helvetica" in document.payload, True))
    cases.append(_case("pdf_has_stream",
                       b"stream\n" in document.payload, True))
    cases.append(_case("pdf_has_text_operator",
                       b") Tj" in document.payload, True))
    cases.append(_case("pdf_has_offline_tag",
                       OFFLINE_TAG.encode("ascii") in document.payload, True))
    cases.append(_case("pdf_contains_manuscript_number",
                       b"SJR-2026-0042" in document.payload, True))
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
    cases.append(_case("pdf_offsets_roundtrip", parsed_offsets,
                       document.object_offsets))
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
    tampered_startxref = re.sub(rb"startxref\n(\d+)", rb"startxref\n1",
                                document.payload, count=1)
    cases.append(_case("pdf_validation_detects_bad_startxref",
                       validate_pdf_bytes(tampered_startxref)[
                           "startxref_offset_valid"], False))
    broken_offsets = document.payload.replace(
        f"{document.object_offsets[1]:010d}".encode("ascii"),
        b"0000000123", 1)
    cases.append(_case("pdf_validation_detects_bad_offset",
                       validate_pdf_bytes(broken_offsets)[
                           "object_offsets_valid"], False))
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
                       ascii_restore(ascii_transliterate("返修提交回执中文")),
                       "返修提交回执中文"))
    cases.append(_case("pdf_date_string_format",
                       pdf_date_string("2026-11-16T11:00:00+00:00"),
                       "D:20261116110000Z"))

    # ---- M. 输入不合规分支 ----
    duplicate_section = _deep_copy(material)
    duplicate_section["revised_manuscript"]["sections"][1]["section_id"] = "3.1"
    cases.append(_expect_raises(
        "duplicate_section_id_raises", ManuscriptStructureError,
        lambda: parse_input(duplicate_section)))
    missing_title = _deep_copy(material)
    missing_title["revised_manuscript"]["sections"][0].pop("title")
    cases.append(_expect_raises(
        "missing_section_title_raises", ManuscriptStructureError,
        lambda: parse_input(missing_title)))
    orphan_change = _deep_copy(material)
    orphan_change["revised_manuscript"]["change_log"][0]["section_id"] = "9.9"
    cases.append(_expect_raises(
        "orphan_change_section_raises", ManuscriptStructureError,
        lambda: parse_input(orphan_change)))
    missing_anchor = _deep_copy(material)
    missing_anchor["revised_manuscript"]["change_log"][0].pop("anchor")
    cases.append(_expect_raises(
        "missing_change_anchor_raises", ManuscriptStructureError,
        lambda: parse_input(missing_anchor)))
    duplicate_response = _deep_copy(material)
    duplicate_response["response_letter_entries"][1]["entry_id"] = "RL-01"
    cases.append(_expect_raises(
        "duplicate_response_id_raises", ResponseLetterError,
        lambda: parse_input(duplicate_response)))
    duplicate_comment = _deep_copy(material)
    duplicate_comment["response_letter_entries"][1]["comment_id"] = "C-01"
    cases.append(_expect_raises(
        "duplicate_comment_id_raises", ResponseLetterError,
        lambda: parse_input(duplicate_comment)))
    missing_location = _deep_copy(material)
    missing_location["response_letter_entries"][0].pop("change_location")
    cases.append(_expect_raises(
        "missing_change_location_raises", ResponseLetterError,
        lambda: parse_input(missing_location)))
    empty_responses = _deep_copy(material)
    empty_responses["response_letter_entries"] = []
    cases.append(_expect_raises(
        "empty_responses_raises", ResponseLetterError,
        lambda: parse_input(empty_responses)))
    duplicate_file = _deep_copy(material)
    duplicate_file["file_manifest"][1]["name"] = "manuscript_revised.md"
    cases.append(_expect_raises(
        "duplicate_file_name_raises", ManifestConsistencyError,
        lambda: parse_input(duplicate_file)))
    missing_content = _deep_copy(material)
    missing_content["file_manifest"][0]["content"] = ""
    cases.append(_expect_raises(
        "missing_file_content_raises", ManifestConsistencyError,
        lambda: parse_input(missing_content)))
    missing_venue = _deep_copy(material)
    missing_venue["submission"].pop("venue")
    cases.append(_expect_raises(
        "missing_venue_raises", ArchiveRecordError,
        lambda: parse_input(missing_venue)))
    bad_version = _deep_copy(material)
    bad_version["submission"]["version"] = "draft"
    cases.append(_expect_raises(
        "bad_submission_version_raises", ArchiveRecordError,
        lambda: parse_input(bad_version)))

    # ---- N. 上游意见编号对照 ----
    cross_available = cross_check_upstream_comment_ids(
        parsed_input["responses"],
        {"available": True,
         "comment_ids": ["C-01", "C-02", "C-03", "C-99", "EV-01", "RS-01"]})
    cases.append(_case("upstream_cross_verifiable",
                       cross_available["verifiable"], True))
    cases.append(_case("upstream_cross_matched",
                       cross_available["matched_comment_ids"],
                       ["C-01", "C-02", "C-03"]))
    cases.append(_case("upstream_cross_upstream_only",
                       cross_available["upstream_only_comment_ids"], ["C-99"]))
    cases.append(_case("upstream_cross_excludes_other_families",
                       "EV-01" in cross_available["upstream_comment_ids"]
                       or "RS-01" in cross_available["upstream_comment_ids"],
                       False))
    cases.append(_case("upstream_cross_prefix_family",
                       cross_available["upstream_prefix_family"], ["C"]))
    cases.append(_case("upstream_cross_local_only_empty",
                       cross_available["local_only_comment_ids"], []))
    cases.append(_case("upstream_cross_all_local_answered",
                       cross_available["all_local_answered"], True))
    cross_missing = cross_check_upstream_comment_ids(
        parsed_input["responses"], {"available": False})
    cases.append(_case("upstream_cross_missing_not_verifiable",
                       cross_missing["verifiable"], False))
    cases.append(_case("upstream_cross_missing_matched_empty",
                       cross_missing["matched_comment_ids"], []))
    cases.append(_case("upstream_cross_missing_detail_kept",
                       bool(cross_missing["detail"]), True))
    cross_partial = cross_check_upstream_comment_ids(
        parsed_input["responses"],
        {"available": True, "comment_ids": ["C-01"]})
    cases.append(_case("upstream_cross_partial_local_only",
                       cross_partial["local_only_comment_ids"],
                       ["C-02", "C-03"]))
    cases.append(_case("upstream_cross_partial_all_answered_false",
                       cross_partial["all_local_answered"], False))
    cases.append(_case("identifier_prefix_known",
                       identifier_prefix("C-01"), "C"))
    cases.append(_case("identifier_prefix_none", identifier_prefix("01"), ""))

    # ---- O. 产物渲染 ----
    markdown = render_receipt_markdown(
        bundle, bundle["coverage"], bundle["archive"], bundle["manifest"],
        bundle["manifest_content"], bundle["commitment_check"],
        bundle["ledger"], bundle["ledger_check"], bundle["upstream"],
        validation)
    cases.append(_case("markdown_has_offline_tag", OFFLINE_TAG in markdown, True))
    cases.append(_case("markdown_has_offline_statement",
                       OFFLINE_STATEMENT in markdown, True))
    cases.append(_case("markdown_has_archive_statement",
                       ARCHIVE_STATEMENT in markdown, True))
    cases.append(_case("markdown_has_number", "SJR-2026-0042" in markdown, True))
    cases.append(_case("markdown_free_of_unfilled_tokens",
                       PLACEHOLDER_RE.search(markdown) is None, True))
    corr_rows = correspondence_rows(bundle["coverage"])
    cases.append(_case("correspondence_csv_row_count", len(corr_rows), 3))
    cases.append(_case("correspondence_csv_first_entry",
                       corr_rows[0]["entry_id"], "RL-01"))
    arch_rows = archive_rows(record, parsed_input["priors"], bundle["ledger"])
    cases.append(_case("archive_csv_row_count", len(arch_rows), 2))
    cases.append(_case("archive_csv_last_kind", arch_rows[-1]["kind"],
                       "resubmission"))
    cases.append(_case("archive_csv_hash_present",
                       bool(arch_rows[-1]["record_sha256"]), True))
    manifest_csv = manifest_rows_for_csv(bundle["manifest"])
    cases.append(_case("manifest_csv_row_count", len(manifest_csv), 3))
    cases.append(_case("manifest_csv_sha_match_flag",
                       manifest_csv[0]["sha256_match"], "1"))
    payload = render_receipt_json(
        bundle, bundle["coverage"], bundle["archive"], bundle["manifest"],
        bundle["manifest_content"], bundle["commitment_check"],
        bundle["ledger"], bundle["ledger_check"], bundle["upstream"],
        validation)
    cases.append(_case("json_payload_has_state", payload["overall_state"],
                       STATUS_COMPLETE))
    cases.append(_case("json_payload_block_count", len(payload) >= 25, True))
    cases.append(_case("json_payload_disclaimers",
                       len(payload["disclaimers"]) >= 6, True))
    cases.append(_case("json_payload_offline_tag",
                       payload["offline_tag"], OFFLINE_TAG))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True, "actual": 1,
                             "expected": 1}])["passed"], 1))
    cases.append(_case("receipt_lines_contain_key_facts",
                       all(token in "\n".join(lines) for token in
                           ("SJR-2026-0042", OFFLINE_TAG, "3.1")), True))
    cases.append(_case("receipt_lines_carry_page_sections",
                       sum(1 for line in lines
                           if line.startswith(PDF_SECTION_MARKER)) >= 6, True))
    return cases


# ---------------------------------------------------------------------------
# 16. 步骤类
# ---------------------------------------------------------------------------


class Step096(Step):
    """096 resubmission：返修稿与回复信一一对应核对 + 提交记录归档（人工闸门）。"""

    SPEC_NUM = 96  # 与 steps_data.py 的 num=96 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把研究者在期刊系统完成的返修提交转成可核对、可归档的回执记录："
        "按「章节编号→章节标题→修订锚点→稿件正文子串」四级定位核对回复信"
        "每条回应声称的修改位置是否真的存在于返修稿，用增广路最大二部匹配"
        "量化一一对应程度，并要求每条实质修订都被至少一条回应解释"
        "（反向差集为空）；核对提交记录的版本单调性、稿件编号唯一性、"
        "提交时间与终稿的先后关系，用哈希链把历次提交串成可复算的存档台账；"
        "对文件清单逐份独立复算 SHA-256 与字节数。"
        "输出合法 PDF 1.4 回执、中文全文、结构化 JSON 与三张明细表。"
        "本步不联网、不代替作者提交，也不代替期刊作出最终决定。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: dict[str, Any] | None = None
        self.upstream: dict[str, Any] = {}
        self.document: PDFDocument | None = None
        self.pdf_validation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    def run(self) -> StepResult:
        """装载 → 核对 → 归档 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_STEP])
        payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_bundle(
            self.parsed,
            upstream=self.upstream,
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if bundle is None:
            raise PDFBuildError("回执结果未生成，拒绝写出空产物")
        store = self.store
        coverage: CoverageReport = bundle["coverage"]
        archive: ArchiveCheck = bundle["archive"]
        manifest = bundle["manifest"]
        manifest_content = bundle["manifest_content"]
        commitment_check = bundle["commitment_check"]
        ledger = bundle["ledger"]
        ledger_check = bundle["ledger_check"]

        lines = receipt_logical_lines(
            bundle, coverage, archive, manifest, manifest_content,
            commitment_check, bundle["upstream"], ledger_check)
        self.document = build_pdf_document(
            lines,
            title=f"Resubmission receipt {bundle['submission'].manuscript_id}".strip(),
            author=bundle["submission"].submitter or "unrecorded submitter",
            creation_date=bundle["generated_at"],
            line_width=int(self.ctx.config_value(
                "resubmission_pdf_line_width", PDF_LINE_WIDTH)),
            lines_per_page=int(self.ctx.config_value(
                "resubmission_pdf_lines_per_page", PDF_LINES_PER_PAGE)),
            font_size=int(self.ctx.config_value(
                "resubmission_pdf_font_size", PDF_FONT_SIZE)),
            leading=int(self.ctx.config_value(
                "resubmission_pdf_leading", PDF_LEADING)),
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
            bundle, coverage, archive, manifest, manifest_content,
            commitment_check, ledger, ledger_check, bundle["upstream"],
            self.pdf_validation)
        written.append(store.write_text(ARTIFACT_MD, markdown))
        payload = render_receipt_json(
            bundle, coverage, archive, manifest, manifest_content,
            commitment_check, ledger, ledger_check, bundle["upstream"],
            self.pdf_validation)
        written.append(store.write_json(ARTIFACT_JSON, payload))
        written.append(store.write_csv(
            ARTIFACT_CORRESPONDENCE_CSV, correspondence_rows(coverage),
            ("entry_id", "comment_id", "change_location", "revision_ref",
             "locate_status", "locate_label", "located_section_id",
             "covered_change_ids", "covered_total", "matched_similarity",
             "detail")))
        written.append(store.write_csv(
            ARTIFACT_ARCHIVE_CSV,
            archive_rows(bundle["submission"], bundle["priors"], ledger),
            ("kind", "version", "manuscript_number", "submitted_at",
             "prev_hash", "record_sha256", "note")))
        written.append(store.write_csv(
            ARTIFACT_MANIFEST_CSV, manifest_rows_for_csv(manifest),
            ("name", "declared_sha256", "recomputed_sha256", "sha256_match",
             "declared_size", "recomputed_size", "size_match",
             "required_document", "issues")))
        written.append(store.write_jsonl(
            ARTIFACT_LEDGER, [dict(item) for item in ledger]))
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
                                        self.recomputed)))

        return self.ctx.result(
            artifacts=written,
            metrics={
                "overall_state": bundle["overall_state"],
                "venue": bundle["submission"].venue,
                "manuscript_id": bundle["submission"].manuscript_id,
                "manuscript_number": bundle["submission"].manuscript_number,
                "version": bundle["submission"].version,
                "submitted_at": bundle["submission"].submitted_at,
                "response_total": len(bundle["responses"]),
                "change_total": len(bundle["changes"]),
                "section_total": len(bundle["sections"]),
                "forward_ok": coverage.forward_ok,
                "reverse_ok": coverage.reverse_ok,
                "one_to_one": coverage.one_to_one,
                "matching_size": coverage.matching_size,
                "unmatched_entry_total": len(coverage.unmatched_entry_ids),
                "uncovered_change_total": len(coverage.uncovered_change_ids),
                "commitment_total": commitment_check["total"],
                "commitment_fulfilled_total": commitment_check["fulfilled_total"],
                "archive_status": archive.status,
                "version_monotonic": archive.version_monotonic,
                "manuscript_number_unique": archive.number_unique,
                "ledger_length": ledger_check["length"],
                "ledger_consistent": ledger_check["consistent"],
                "manifest_total": len(manifest),
                "manifest_sha256_matched": sum(
                    1 for row in manifest if row.sha256_match),
                "manifest_content_consistent": manifest_content["consistent"],
                "upstream_available": bool(self.upstream.get("available")),
                "pdf_byte_length": self.document.byte_length,
                "pdf_page_count": self.document.page_count,
                "pdf_validation_ok": bool(self.pdf_validation.get("all_ok")),
                "offline_resubmission": True,
                "requires_human_confirmation": True,
                "human_gate_state": bundle["human_gate_state"],
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle["fingerprint"],
            },
            note=("回执只归档研究者录入的返修提交记录：没有联网、没有代替作者"
                  "提交、没有编造稿件编号或提交时间；修订稿与回复信的对应关系"
                  "逐条定位核对、反向覆盖差集必须为空、提交记录按版本与时间"
                  "核对并以哈希链存档、文件清单摘要逐份独立复算。"
                  "最终决定仍由期刊与审稿人作出。"),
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
        recomputed_coverage = build_correspondence(
            bundle["responses"], bundle["sections"], bundle["changes"])
        stored_coverage = _as_mapping(payload.get("coverage"))
        report["checks"].append({
            "name": "coverage_recomputed_matches",
            "ok": (recomputed_coverage.forward_ok
                   == _as_bool(stored_coverage.get("forward_ok"))
                   and recomputed_coverage.reverse_ok
                   == _as_bool(stored_coverage.get("reverse_ok"))
                   and recomputed_coverage.uncovered_change_ids
                   == _as_text_list(stored_coverage.get("uncovered_change_ids"))
                   and recomputed_coverage.matching_size
                   == _as_int(stored_coverage.get("matching_size"), -1)),
            "detail": "从产物读回的一一对应结论与重新计算一致",
        })
        recomputed_archive = check_submission_archive(
            bundle["submission"], bundle["priors"])
        stored_archive = _as_mapping(payload.get("archive"))
        report["checks"].append({
            "name": "archive_recomputed_matches",
            "ok": (recomputed_archive.to_dict() == stored_archive),
            "detail": "提交记录存档核对结论重新计算一致",
        })
        recomputed_manifest = check_file_manifest(bundle["files"])
        stored_manifest = [_as_mapping(item) for item
                           in _as_sequence(payload.get("manifest_check"))]
        report["checks"].append({
            "name": "manifest_recomputed_matches",
            "ok": ([row.to_dict() for row in recomputed_manifest]
                   == stored_manifest),
            "detail": "文件清单复算结论重新计算一致",
        })
        report["checks"].append({
            "name": "pdf_bytes_valid_on_disk",
            "ok": bool(pdf_checks.get("all_ok")),
            "detail": (f"磁盘上的 PDF 字节结构校验 all_ok="
                       f"{pdf_checks.get('all_ok')}"),
        })
        report["checks"].append({
            "name": "markdown_carries_offline_notice",
            "ok": OFFLINE_TAG in markdown and OFFLINE_STATEMENT in markdown,
            "detail": "中文全文含离线声明标记与说明",
        })
        try:
            corr_rows = io.read_csv(self.store.resolve(ARTIFACT_CORRESPONDENCE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            corr_rows = []
        report["checks"].append({
            "name": "correspondence_csv_row_count_matches",
            "ok": len(corr_rows) == len(bundle["responses"]),
            "detail": (f"对应核对表 {len(corr_rows)} 行 / 回复条目 "
                       f"{len(bundle['responses'])} 条"),
        })
        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["pdf_validation"] = pdf_checks
        report["overall_state"] = bundle["overall_state"]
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
        coverage = _as_mapping(payload.get("coverage"))
        archive = _as_mapping(payload.get("archive"))
        manifest_check = [_as_mapping(item) for item
                          in _as_sequence(payload.get("manifest_check"))]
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
            name="resubmission_pdf_exists_and_is_pdf",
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
        required_blocks = ("submission", "prior_submissions", "revised_sections",
                           "change_entries", "response_entries", "commitments",
                           "file_manifest", "coverage", "archive",
                           "archive_ledger", "manifest_check", "upstream",
                           "pdf_validation", "disclaimers")
        missing_blocks = [block for block in required_blocks
                          if block not in payload]
        checks.append(Check(
            name="structured_receipt_complete",
            passed=(not missing_blocks and bool(payload.get("fingerprint"))),
            detail=(f"结构化回执区块 {len(required_blocks) - len(missing_blocks)}"
                    f"/{len(required_blocks)} 齐备，缺失 {missing_blocks}"),
            evidence=ARTIFACT_JSON))

        # 7. 一一对应：从产物读回的结论与重新计算一致
        recomputed_coverage = build_correspondence(
            bundle["responses"], bundle["sections"], bundle["changes"])
        checks.append(Check(
            name="correspondence_recomputed_matches",
            passed=(recomputed_coverage.forward_ok
                    == _as_bool(coverage.get("forward_ok"))
                    and recomputed_coverage.reverse_ok
                    == _as_bool(coverage.get("reverse_ok"))
                    and recomputed_coverage.matching_size
                    == _as_int(coverage.get("matching_size"), -1)),
            detail=(f"正向={coverage.get('forward_ok')}，"
                    f"反向={coverage.get('reverse_ok')}，"
                    f"最大匹配 {_as_int(coverage.get('matching_size'), -1)}，"
                    f"重新计算一致"),
            evidence=ARTIFACT_JSON))

        # 8. 每条回应的修改位置都能在返修稿中定位
        rows = [_as_mapping(item) for item
                in _as_sequence(coverage.get("rows"))]
        unmatched = _as_text_list(coverage.get("unmatched_entry_ids"))
        located_rows = [row for row in rows
                        if _as_text(row.get("locate_status")) not in
                        (LOCATE_UNMATCHED, LOCATE_EMPTY)]
        checks.append(Check(
            name="every_response_location_located_in_manuscript",
            passed=(bool(rows) and len(located_rows) == len(rows)
                    and not unmatched),
            detail=(f"回应条目 {len(rows)} 条，全部定位成功="
                    f"{len(located_rows) == len(rows)}，"
                    f"未定位 {unmatched}"),
            evidence=ARTIFACT_JSON))

        # 9. 反向覆盖差集为空（每条实质修订都被回应解释）
        uncovered = _as_text_list(coverage.get("uncovered_change_ids"))
        checks.append(Check(
            name="reverse_coverage_difference_empty",
            passed=(bool(rows) and not uncovered
                    and _as_bool(coverage.get("reverse_ok"))),
            detail=(f"未被任何回应解释的修订 {len(uncovered)} 条：{uncovered}；"
                    f"修订总数 {_as_int(coverage.get('change_total'), -1)}"),
            evidence=ARTIFACT_CORRESPONDENCE_CSV))

        # 10. 提交记录存档：版本单调 + 编号唯一
        recomputed_archive = check_submission_archive(
            bundle["submission"], bundle["priors"])
        checks.append(Check(
            name="submission_record_archived_monotonic_and_unique",
            passed=(recomputed_archive.to_dict() == archive
                    and _as_bool(archive.get("version_monotonic"))
                    and _as_bool(archive.get("number_unique"))
                    and not _as_text_list(archive.get("duplicate_numbers"))),
            detail=(f"版本单调={archive.get('version_monotonic')}，"
                    f"本次版本 {_as_int(archive.get('version'), -1)}，"
                    f"历史最高 {_as_int(archive.get('highest_prior_version'), -1)}，"
                    f"编号唯一={archive.get('number_unique')}"),
            evidence=ARTIFACT_JSON))

        # 11. 提交时间已登记且不早于终稿时间
        checks.append(Check(
            name="submission_time_not_before_final_letter",
            passed=(bool(bundle["submission"].submitted_at)
                    and _as_bool(archive.get("submitted_at_present"))
                    and _as_bool(archive.get("not_before_letter"))
                    and _as_bool(archive.get("not_before_manuscript"))
                    and _as_text(archive.get("status")) != STATUS_INVALID),
            detail=(f"提交时间 {bundle['submission'].submitted_at or '未记录'}，"
                    f"回复信定稿 "
                    f"{bundle['submission'].letter_finalized_at or '未记录'}，"
                    f"存档状态 {archive.get('status')}"),
            evidence=ARTIFACT_JSON))

        # 11b. 稿件编号的核对状态被区分记录（缺失 / 重复 / 合规）
        checks.append(Check(
            name="manuscript_number_status_recorded",
            passed=(_as_text(archive.get("number_status"))
                    in (STATUS_OK, STATUS_MISSING, STATUS_INVALID)
                    and _as_bool(archive.get("number_present"))
                    == bool(bundle["submission"].manuscript_number)
                    and _as_bool(archive.get("number_unique"))
                    == (not _as_text_list(archive.get("duplicate_numbers")))),
            detail=(f"稿件编号 {bundle['submission'].manuscript_number or '未登记'}，"
                    f"核对状态 {archive.get('number_status')}，"
                    f"唯一={archive.get('number_unique')}"),
            evidence=ARTIFACT_JSON))

        # 12. 提交记录哈希链自检一致
        stored_ledger_check = _as_mapping(payload.get("archive_ledger_check"))
        recomputed_ledger = verify_archive_ledger(
            [_as_mapping(item) for item
             in _as_sequence(payload.get("archive_ledger"))])
        checks.append(Check(
            name="submission_ledger_hash_chain_consistent",
            passed=(bool(recomputed_ledger.get("consistent"))
                    and _as_bool(stored_ledger_check.get("consistent"))
                    and recomputed_ledger.get("head_sha256")
                    == stored_ledger_check.get("head_sha256")),
            detail=(f"台账长度 {recomputed_ledger.get('length')}，"
                    f"链自检={recomputed_ledger.get('consistent')}，"
                    f"链头 {str(recomputed_ledger.get('head_sha256'))[:16]}"),
            evidence=ARTIFACT_LEDGER))

        # 13. 文件清单 SHA-256 可独立复算
        recomputed_manifest = check_file_manifest(bundle["files"])
        sha_matched = sum(1 for row in recomputed_manifest if row.sha256_match)
        size_matched = sum(1 for row in recomputed_manifest if row.size_match)
        checks.append(Check(
            name="file_manifest_sha256_independently_recomputed",
            passed=(bool(recomputed_manifest)
                    and sha_matched == len(recomputed_manifest)
                    and size_matched == len(recomputed_manifest)
                    and [row.to_dict() for row in recomputed_manifest]
                    == manifest_check),
            detail=(f"清单 {len(recomputed_manifest)} 份，"
                    f"摘要复算一致 {sha_matched} 份，"
                    f"字节数一致 {size_matched} 份"),
            evidence=ARTIFACT_MANIFEST_CSV))

        # 14. 清单内容与材料互相印证（锚点与修改位置都能在登记正文中找到）
        manifest_content = _as_mapping(payload.get("manifest_content_check"))
        checks.append(Check(
            name="manifest_content_cross_check_consistent",
            passed=(_as_bool(manifest_content.get("verifiable"))
                    and _as_bool(manifest_content.get("consistent"))
                    and not _as_text_list(
                        manifest_content.get("missing_anchor_ids"))
                    and not _as_text_list(
                        manifest_content.get("missing_location_entry_ids"))),
            detail=(f"内容印证可执行={manifest_content.get('verifiable')}，"
                    f"一致={manifest_content.get('consistent')}，"
                    f"锚点缺失 "
                    f"{_as_text_list(manifest_content.get('missing_anchor_ids'))}"),
            evidence=ARTIFACT_JSON))

        # 15. 对应核对表 CSV 行数与回复条目数一致
        try:
            corr_rows = io.read_csv(
                self.store.resolve(ARTIFACT_CORRESPONDENCE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            corr_rows = []
        checks.append(Check(
            name="correspondence_csv_matches_response_entries",
            passed=(len(corr_rows) == len(bundle["responses"])
                    and len(corr_rows) >= 1),
            detail=(f"对应核对表 CSV {len(corr_rows)} 行 / 回复条目 "
                    f"{len(bundle['responses'])} 条"),
            evidence=ARTIFACT_CORRESPONDENCE_CSV))

        # 16. 提交记录存档表 CSV 行数与台账长度一致
        try:
            arch_rows = io.read_csv(self.store.resolve(ARTIFACT_ARCHIVE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            arch_rows = []
        checks.append(Check(
            name="archive_csv_matches_ledger_length",
            passed=(len(arch_rows)
                    == _as_int(stored_ledger_check.get("length"), -1)
                    and bool(arch_rows)),
            detail=(f"存档表 CSV {len(arch_rows)} 行 / 台账长度 "
                    f"{_as_int(stored_ledger_check.get('length'), -1)}"),
            evidence=ARTIFACT_ARCHIVE_CSV))

        # 17. 承诺条目全部挂接到真实存在的回复意见
        commitment_check = _as_mapping(payload.get("commitment_check"))
        checks.append(Check(
            name="commitments_linked_to_response_entries",
            passed=(_as_int(commitment_check.get("dangling_total"), -1) == 0
                    and _as_int(commitment_check.get("unbacked_total"), -1) == 0
                    and _as_int(commitment_check.get("total"), -1)
                    == len(bundle["commitments"])),
            detail=(f"承诺 {commitment_check.get('total')} 条，"
                    f"挂不上回复信 {commitment_check.get('dangling_total')} 条，"
                    f"无修订支撑 {commitment_check.get('unbacked_total')} 条"),
            evidence=ARTIFACT_JSON))

        # 18. 回执明确声明未联网提交（PDF 与全文同时含标记）
        checks.append(Check(
            name="offline_resubmission_declared",
            passed=(OFFLINE_TAG.encode("ascii") in pdf_bytes
                    and OFFLINE_TAG in markdown
                    and _as_text_list(payload.get("disclaimers")) != []),
            detail=("PDF 字节与中文全文均含离线声明标记，"
                    "结构化回执含声明条目"),
            evidence=ARTIFACT_JSON))

        # 19. 人工闸门状态如实记录
        gate_state = bundle["human_gate_state"]
        stored_gate = _as_text(payload.get("human_gate_state"))
        checks.append(Check(
            name="human_gate_state_recorded",
            passed=(gate_state in {HUMAN_CONFIRMED, HUMAN_AWAITING}
                    and stored_gate == gate_state),
            detail=(f"人工闸门状态 {gate_state}；"
                    f"确认人 {bundle['human_confirmed_by'] or '未记录'}；"
                    f"产物记录值 {stored_gate or '未记录'}"),
            evidence=ARTIFACT_JSON))

        # 20. 上游 095 的可用性被如实记录
        upstream_available = bool(self.upstream.get("available"))
        upstream_reason = _as_text(self.upstream.get("reason"))
        stored_upstream = _as_mapping(payload.get("upstream"))
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=(upstream_available
                    == _as_bool(stored_upstream.get("available"))
                    and (upstream_available or bool(upstream_reason))),
            detail=(f"上游 095 可用={upstream_available}，"
                    f"不可用原因已记录="
                    f"{bool(upstream_reason) or upstream_available}"),
            evidence=ARTIFACT_JSON))

        # 20b. 上游意见编号对照可执行且与本步结论一致
        stored_cross = _as_mapping(
            payload.get("upstream_comment_id_cross_check"))
        recomputed_cross = cross_check_upstream_comment_ids(
            bundle["responses"], self.upstream)
        checks.append(Check(
            name="upstream_comment_id_crosscheck_consistent",
            passed=(stored_cross.get("verifiable")
                    == recomputed_cross["verifiable"]
                    and _as_text_list(stored_cross.get("matched_comment_ids"))
                    == recomputed_cross["matched_comment_ids"]
                    and _as_text_list(
                        stored_cross.get("local_only_comment_ids"))
                    == recomputed_cross["local_only_comment_ids"]),
            detail=(f"上游对照可执行={recomputed_cross['verifiable']}，"
                    f"共有意见编号 {len(recomputed_cross['matched_comment_ids'])} 个，"
                    f"仅本步出现 "
                    f"{recomputed_cross['local_only_comment_ids']}，"
                    f"仅上游出现 "
                    f"{recomputed_cross['upstream_only_comment_ids']}"),
            evidence=ARTIFACT_JSON))

        # 21. 核验记录与内嵌自测已写出
        verification = self._read_json(ARTIFACT_VERIFICATION)
        selftest = self._read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            name="verification_and_selftest_records_written",
            passed=(_as_int(selftest.get("total"), 0) >= 40
                    and _as_int(selftest.get("passed"), 0)
                    == _as_int(selftest.get("total"), -1)
                    and _as_int(verification.get("artifact_count"), 0) >= 4),
            detail=(f"内嵌自测 {_as_int(selftest.get('passed'), 0)}/"
                    f"{_as_int(selftest.get('total'), 0)} 通过，"
                    f"核验记录登记 {_as_int(verification.get('artifact_count'), 0)} "
                    "个产物"),
            evidence=ARTIFACT_SELFTEST))

        # 22. 总体状态与各分项结论自洽（不是硬编码状态）
        stored_state = _as_text(payload.get("overall_state"))
        recomputed_state = bundle["overall_state"]
        checks.append(Check(
            name="overall_state_consistent_with_components",
            passed=stored_state == recomputed_state,
            detail=(f"产物记录的总体状态 {stored_state}；"
                    f"由分项结论重新推出的状态 {recomputed_state}"),
            evidence=ARTIFACT_JSON))

        # 23. 声明 complete 时不得残留任何 pending 字段
        pending_fields = _as_text_list(archive.get("pending_fields"))
        checks.append(Check(
            name="complete_state_has_no_pending_archive_fields",
            passed=(stored_state != STATUS_COMPLETE or not pending_fields),
            detail=(f"声明 {stored_state} 时待补字段数 {len(pending_fields)}；"
                    f"待补清单 {pending_fields}"),
            evidence=ARTIFACT_JSON))

        # 24. 磁盘复算一致
        recomputed = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed.get('checks')))} "
                    f"项，一致={recomputed.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 25. 返修稿与回复信的一一对应结论在正文与表中口径一致
        csv_located = [row for row in corr_rows
                       if _as_text(row.get("locate_status"))
                       not in (LOCATE_UNMATCHED, LOCATE_EMPTY)]
        checks.append(Check(
            name="correspondence_table_agrees_with_json_rows",
            passed=(len(csv_located) == len(located_rows)
                    and len(corr_rows) == len(rows)),
            detail=(f"CSV 中定位成功 {len(csv_located)} 行 / JSON 中 "
                    f"{len(located_rows)} 行，总行数 {len(corr_rows)} vs "
                    f"{len(rows)}"),
            evidence=ARTIFACT_CORRESPONDENCE_CSV))
        return checks


# ---------------------------------------------------------------------------
# 17. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 096 resubmission：返修提交回执归档与一一对应核对")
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


STEP_CLASS = Step096


if __name__ == "__main__":
    _sys.exit(main())


