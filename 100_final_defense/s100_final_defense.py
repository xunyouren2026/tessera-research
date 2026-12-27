# -*- coding: utf-8 -*-
"""步骤 100/100 · final_defense：正式答辩记录、终稿修订闭环与提交归档。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=100 记录，本模块不另写一套）：
    职责  : 正式答辩，记录评委问题；修订并提交学位论文终稿
    输入  : 099（模拟答辩遗留项）+ 097（论文整合稿）
    输出  : 答辩记录 + 论文终稿提交回执
    产物  : outputs/100_final_thesis.pdf（合法 PDF 1.4）
    验收  : 评委问题逐条记录；修订项闭环；终稿按学校系统提交并存档
    关联  : researchkit 技能映射 H4 thesis_format

本模块把「研究者已经完成正式答辩、按评委意见修订了论文终稿、并在学校
学位系统提交了终稿」这一串事实，转成**可复算、可核对、可归档**的记录
工作。核心计算链分四段闭环加一段归档：

    1. **评委问题逐条记录**（``build_question_ledger`` / ``question_coverage``）：
       答辩委员会逐条提问都必须有对应记录行；每条提问的评委、意见类型、
       涉及章节、修订要求与答复必须齐全；每条修订要求要么由至少一条修订
       记录落实，要么登记明确的不修订理由；答辩会议纪要登记的提问总数与
       本步记录条数的**差集必须为空**，否则判为漏记或口径不一致。
    2. **修订项闭环**（``locate_anchor`` / ``build_revision_closure``）：
       每条修订记录都必须能在论文终稿中按「章节编号 → 章节序号 → 章节标题
       → 正文锚点」四级字符串锚点定位到实际修改；定位不到的修订一律记为
       未闭环，并逐条写明缺失依据。
    3. **模拟答辩遗留项消化**（``build_leftover_closure`` /
       ``cross_check_upstream_leftovers``）：099 遗留的未闭环义务要么在
       终稿中被吸收，要么明确转入终稿的某一段落并给出可定位锚点；暂缓
       项如实登记为未闭环，不被静默丢弃。
    4. **终稿提交并存档**（``check_submission_archive`` /
       ``build_submission_ledger`` / ``check_file_manifest``）：终稿版本号
       相对历史提交严格单调、提交时间不得早于答辩时间与终稿定稿时间、
       稿件编号唯一；文件清单中每份文件的 SHA-256 由程序按录入正文独立
       复算；历次提交串成可复算的哈希链台账。
    5. **产物装配**（``build_thesis_pdf`` / ``render_*``）：产出合法 PDF 1.4
       终稿（纯标准库装配 Catalog/Pages/Page/Contents/Font 对象，按写入前
       字节长度精确计算 xref 偏移，附 trailer / startxref / %%EOF）、同名
       中文全文 .md、结构化 .json、答辩记录表 .csv、修订闭环表 .csv、提交
       归档 .json 与核验记录。

程序不做、也绝不伪装做的事：
    * 不替人答辩、不替评委提问：评委提问只能由研究者在答辩现场录入，程序
      只做记录、核对与归档，产物中明确声明未代替评委提问。
    * 不联网提交：运行环境无网络，本模块不访问任何学校学位系统，只处理
      研究者已经录入的提交记录与回执字段，产物中明确声明未联网提交。
    * 不伪造提交：没有真实提交记录时相关字段一律记为 pending，不编造稿件
      编号、提交时间、版本号或系统受理号。
    * 不替评委做结论：意见是否采纳、是否修订由答辩委员会决定，程序只登记
      决定与理由。
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 声明。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 100_final_defense/s100_final_defense.py --self-test
    python 100_final_defense/s100_final_defense.py --selftest
    python -m research_agent run 100 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Callable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（100_final_defense/），不是 Python 包。
# 加入项目根，使本文件独立运行 `--self-test` 时仍能导入 research_agent 框架。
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
# 0. 常量、受控枚举、机器标记与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 100
SLUG = "final_defense"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源（PDF 产物）。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel              # 100_final_thesis.pdf
ARTIFACT_MD = "100_final_thesis.md"                         # 同名中文全文
ARTIFACT_JSON = "100_final_defense.json"                    # 结构化总报告
ARTIFACT_DEFENSE_CSV = "100_defense_record.csv"             # 答辩记录表
ARTIFACT_REVISION_CSV = "100_revision_closure.csv"          # 修订闭环表
ARTIFACT_LEFTOVER_CSV = "100_leftover_closure.csv"          # 遗留项处置表
ARTIFACT_ARCHIVE_JSON = "100_submission_archive.json"       # 提交归档
ARTIFACT_RECEIPT_MD = "100_defense_receipt.md"              # 答辩记录与回执全文
ARTIFACT_PDF_LAYOUT = "100_pdf_layout.json"                 # PDF 对象布局
ARTIFACT_SELFTEST = "100_self_test.json"                    # 内嵌自测记录
ARTIFACT_VERIFICATION = "100_verification.json"             # 核验记录

INPUT_NAME = "100_input"
UPSTREAM_SIMULATION = 99
UPSTREAM_DRAFT = 97

# 评委对论文的决定。
DECISION_REVISE = "revise"
DECISION_NOT_REVISE = "not_revise"
ALLOWED_DECISIONS: tuple[str, ...] = (DECISION_REVISE, DECISION_NOT_REVISE)

# 意见类型（受控枚举，未登记的类型归入 other）。
OPINION_TYPES: tuple[str, ...] = (
    "methodology", "data", "writing", "literature",
    "structure", "generalization", "ethics", "other",
)
OPINION_TYPE_LABELS: dict[str, str] = {
    "methodology": "方法",
    "data": "数据",
    "writing": "文字",
    "literature": "文献",
    "structure": "结构",
    "generalization": "外推",
    "ethics": "伦理",
    "other": "其他",
}

# 遗留项处置方式。
DISPOSITION_ABSORBED = "absorbed"        # 已在终稿中消化
DISPOSITION_TRANSFERRED = "transferred"  # 明确转入终稿
DISPOSITION_DEFERRED = "deferred"        # 暂缓（附理由，仍记为未闭环）
ALLOWED_DISPOSITIONS: tuple[str, ...] = (
    DISPOSITION_ABSORBED, DISPOSITION_TRANSFERRED, DISPOSITION_DEFERRED)
DISPOSITION_LABELS: dict[str, str] = {
    DISPOSITION_ABSORBED: "已在终稿消化",
    DISPOSITION_TRANSFERRED: "转入终稿",
    DISPOSITION_DEFERRED: "暂缓（未闭环）",
}

# 记录行的闭环状态。
CLOSURE_CLOSED_BY_REVISION = "closed_by_revision"
CLOSURE_CLOSED_BY_REASON = "closed_by_explicit_reason"
CLOSURE_PENDING = "pending"
CLOSURE_INVALID = "invalid"
CLOSED_CLOSURE_STATES: tuple[str, ...] = (
    CLOSURE_CLOSED_BY_REVISION, CLOSURE_CLOSED_BY_REASON)
CLOSURE_LABELS: dict[str, str] = {
    CLOSURE_CLOSED_BY_REVISION: "已由修订落实",
    CLOSURE_CLOSED_BY_REASON: "已登记不修订理由",
    CLOSURE_PENDING: "待补充",
    CLOSURE_INVALID: "不合规",
}

# 提交记录状态。
SUBMISSION_SUBMITTED = "submitted"
SUBMISSION_PENDING = "pending"
ALLOWED_SUBMISSION_STATUS: tuple[str, ...] = (
    SUBMISSION_SUBMITTED, SUBMISSION_PENDING)

# 核对结论状态。
STATUS_OK = "ok"
STATUS_PENDING = "pending"
STATUS_INVALID = "invalid"
STATUS_MISSING = "missing"

# 修订锚点定位的判定结果。
LOCATE_SECTION_ID = "matched_section_id"
LOCATE_SECTION_NUMBER = "matched_section_number"
LOCATE_SECTION_TITLE = "matched_section_title"
LOCATE_ANCHOR_TEXT = "matched_anchor_text"
LOCATE_UNMATCHED = "unmatched"
LOCATE_EMPTY = "empty_anchor"

LOCATE_LABELS: dict[str, str] = {
    LOCATE_SECTION_ID: "命中章节编号",
    LOCATE_SECTION_NUMBER: "命中章节序号",
    LOCATE_SECTION_TITLE: "命中章节标题",
    LOCATE_ANCHOR_TEXT: "命中章节正文锚点",
    LOCATE_UNMATCHED: "未在终稿中定位到",
    LOCATE_EMPTY: "锚点为空",
}

# 提交清单中必须存在的角色。
REQUIRED_MANIFEST_ROLES: tuple[str, ...] = ("final_thesis_body",)

# 章节标题近似匹配阈值（Jaro-Winkler）。
TITLE_MATCH_THRESHOLD = 0.92

# 时间戳、版本号、稿件编号、摘要等格式约束。
TIMESTAMP_RE = re.compile(
    r"^(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})"
    r"(?:[T ](?P<hh>\d{2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?)?"
    r"\s*(?P<tz>Z|[+-]\d{2}:?\d{2})?$"
)
VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
MANUSCRIPT_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{3,39}$")
WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
TOKEN_RE = re.compile(r"[a-z0-9]+|[㐀-䶿一-鿿]")
TITLE_PUNCT_RE = re.compile(r"[\s:：.。,，;；、·•\-—–_/\\()（）\[\]【】]+")
UNICODE_TAG_RE = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
ASCII_MARKER_RE = re.compile(r"\[U\+[0-9A-Fa-f]{4}(?:[0-9A-Fa-f]{4})?\]")
STARTXREF_RE = re.compile(rb"startxref\s+(\d+)")
TJ_PATTERN = re.compile(rb"\((?:[^()\\]|\\.)*\)\s*Tj")
OBJECT_SCAN_RE = re.compile(rb"(?m)^(\d+) 0 obj")

# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）。
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 10
PDF_TITLE_FONT_SIZE = 13
PDF_SECTION_FONT_SIZE = 11
PDF_LEADING = 14
PDF_MARGIN_LEFT = 54
PDF_TOP_Y = 744
PDF_LINE_WIDTH = 92
PDF_LINES_PER_PAGE = 46
PDF_PRODUCER = "research_agent stdlib pdf14 (step100 final_defense)"

# PDF 固定对象体（全部 ASCII，便于字节级偏移复算）。
PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% step100 final defense thesis; stdlib-pdf-1.4; "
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
QUESTION_TAG = ("QUESTION-LEDGER: EVERY COMMITTEE QUESTION IS RECORDED AND "
                "EVERY REQUIREMENT IS CLOSED BY A REVISION OR BY AN "
                "EXPLICIT REASON")
REVISION_TAG = ("REVISION-CLOSURE: EVERY REVISION REQUIREMENT IS LOCATED IN "
                "THE FINAL THESIS BY A STRING ANCHOR")
LEFTOVER_TAG = ("LEFTOVER-DIGESTION: EVERY SIMULATED-DEFENSE LEFTOVER IS "
                "ABSORBED OR EXPLICITLY CARRIED INTO THE FINAL THESIS")
ARCHIVE_TAG = ("ARCHIVE: VERSION IS MONOTONIC, SUBMISSION TIME IS NOT "
               "EARLIER THAN THE DEFENSE, MANIFEST SHA-256 IS RECOMPUTED")
OFFLINE_TAG = ("OFFLINE-SUBMISSION: NO ONLINE SUBMISSION WAS PERFORMED BY "
               "THIS PROGRAM")
NO_JUDGE_TAG = ("NO-JUDGE-SUBSTITUTION: THE PROGRAM DID NOT ASK THE "
                "COMMITTEE ANY QUESTION")

OFFLINE_STATEMENT = (
    "本程序未联网提交学位论文终稿：仅在本地核对答辩记录、修订闭环与"
    "遗留项处置，并登记、归档提交回执；没有访问任何学校学位系统，"
    "也没有代替作者完成任何提交动作。"
)
NO_JUDGE_STATEMENT = (
    "本程序未代替评委提问：评委问题的文本只能由研究者在答辩现场如实录入，"
    "程序只做逐条记录、差集核对与归档，不生成、不推断任何提问内容。"
)
ARCHIVE_STATEMENT = (
    "本归档由步骤 100 在本地生成，用于记录正式答辩、终稿修订闭环与"
    "学校系统提交回执；它证明录入材料内部自洽，不等于学位系统已经受理"
    "或学位委员会已经作出评定。"
)
PENDING_STATEMENT = (
    "缺少真实提交记录、人工确认或上游证据时，相关字段一律记为 pending："
    "程序不代填提交时间、稿件编号、版本号、系统受理号或遗留项处置结论。"
)
SCOPE_STATEMENT = (
    "步骤 100 只做记录、核对与归档：不替人答辩、不替评委提问、不联网提交、"
    "不替评委决定是否采纳意见，也不评价论文的学术结论。"
)
SYNTHETIC_STATEMENT = (
    "自检模式使用标注为 SYNTHETIC 的合成材料，其产物只用于验证代码路径"
    "真实可执行，不构成任何研究证据。"
)

# 人工闸门状态。
HUMAN_CONFIRMED = "confirmed"
HUMAN_AWAITING = "awaiting_confirmation"

# 总体状态。
STATE_ARCHIVED = "archived"
STATE_NEEDS_REWORK = "needs_rework"

# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」「程序侧错误」
# ---------------------------------------------------------------------------


class FinalDefenseSchemaError(ValueError):
    """答辩与终稿材料的字段、类型或结构不符合 schema。"""


class CommitteeRecordError(ValueError):
    """答辩记录结构非法（问题编号重复、评委不在名单等）。"""


class ThesisStructureError(ValueError):
    """论文终稿的章节结构自相矛盾。"""


class RevisionClosureError(ValueError):
    """修订记录与评委问题、终稿章节之间的挂接关系非法。"""


class ArchiveRecordError(ValueError):
    """提交记录结构非法（版本无法解析、编号缺失等）。"""


class ManifestConsistencyError(ValueError):
    """文件清单结构非法（重名、缺内容、角色缺失等）。"""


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


def _ratio(numerator: float, denominator: float) -> float:
    """安全比值；分母为 0 时返回 0.0。"""
    if not denominator:
        return 0.0
    return numerator / denominator


def _relative_to_root(path: _Path) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(
            PROJECT_ROOT)).replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


def utc_now_iso() -> str:
    """当前 UTC 时间（秒级 ISO）。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
    """标题归一化：折叠空白、剔除标点、统一小写。"""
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
    """经典编辑距离（滚动 DP 矩阵），用于标题近似匹配。"""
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
    """解析 ISO 风格时间戳；带时区则保留 tzinfo，不带时区则为 naive。"""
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
            from datetime import timedelta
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


def parse_version(value: Any) -> tuple[int, ...]:
    """把版本号解析成可比较的整数元组。

    接受 ``v2``、``2``、``v2.0``、``2.0.1``；尾部零被裁掉，因此 ``v2.0``
    与 ``v2`` 等价，``v2.1`` 高于 ``v2``。无法解析时抛 ArchiveRecordError。
    """
    text = _as_text(value).strip()
    if not text:
        raise ArchiveRecordError("版本号为空")
    match = VERSION_RE.match(text)
    if not match:
        raise ArchiveRecordError(f"无法解析的版本号：{text!r}")
    parts = [int(item) for item in match.group(1).split(".")]
    if not parts or parts[0] < 1:
        raise ArchiveRecordError(f"版本号必须为正整数：{text!r}")
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def version_text(value: Any) -> str:
    """把版本号元组渲染成点分文本（用于排序与展示）。"""
    if isinstance(value, (list, tuple)):
        return ".".join(str(int(item)) for item in value)
    return _as_text(value).strip()


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class ThesisSection:
    """论文终稿中的一个章节。"""

    section_id: str = ""
    number: str = ""
    title: str = ""
    body: str = ""
    order: int = 0
    addresses_question_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "number": self.number,
            "title": self.title,
            "body": self.body,
            "body_chars": len(self.body),
            "body_sha256": sha256_text(self.body),
            "order": self.order,
            "addresses_question_ids": list(self.addresses_question_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ThesisSection":
        data = _as_mapping(payload)
        return cls(
            section_id=_as_text(data.get("section_id")).strip(),
            number=_as_text(data.get("number")).strip(),
            title=normalize_space(data.get("title")),
            body=_as_text(data.get("body")),
            order=_as_int(data.get("order"), 0),
            addresses_question_ids=_as_text_list(
                data.get("addresses_question_ids")),
        )

    def normalized_title(self) -> str:
        """归一化后的章节标题。"""
        return normalize_title(self.title)


@dataclass
class ThesisDoc:
    """学位论文终稿（章节 + 版本 + 核心问题回指）。"""

    title: str = ""
    candidate: str = ""
    version: tuple[int, ...] = ()
    version_raw: str = ""
    finalized_at: str = ""
    sections: list[ThesisSection] = field(default_factory=list)
    core_question_refs: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "candidate": self.candidate,
            "version": version_text(self.version),
            "version_raw": self.version_raw,
            "finalized_at": self.finalized_at,
            "section_total": len(self.sections),
            "sections": [section.to_dict() for section in self.sections],
            "core_question_refs": [dict(item)
                                   for item in self.core_question_refs],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ThesisDoc":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        if not version_raw:
            version_raw = _as_text(data.get("version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else ()
        except ArchiveRecordError:
            version = ()
        return cls(
            title=normalize_space(data.get("title")),
            candidate=normalize_space(data.get("candidate")),
            version=version,
            version_raw=version_raw,
            finalized_at=_as_text(data.get("finalized_at")).strip(),
            sections=[ThesisSection.from_dict(item)
                      for item in _as_sequence(data.get("chapters"))],
            core_question_refs=[_as_mapping(item) for item in
                                _as_sequence(data.get("core_question_refs"))],
        )

    def full_text(self) -> str:
        """终稿全文（章节编号 + 标题 + 正文），用于锚点检索。"""
        chunks: list[str] = []
        for section in self.sections:
            chunks.append(f"{section.number} {section.title}")
            chunks.append(section.body)
        return "\n".join(chunks)

    def section_by_id(self) -> dict[str, ThesisSection]:
        """按章节编号索引。"""
        return {section.section_id: section for section in self.sections}


@dataclass
class CommitteeMember:
    """答辩委员会成员。"""

    judge_id: str = ""
    name: str = ""
    role: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "judge_id": self.judge_id,
            "name": self.name,
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommitteeMember":
        data = _as_mapping(payload)
        return cls(
            judge_id=_as_text(data.get("judge_id")).strip(),
            name=normalize_space(data.get("name")),
            role=normalize_space(data.get("role")),
        )


@dataclass
class CommitteeQuestion:
    """答辩现场被记录下来的一条评委提问及其处理。"""

    question_id: str = ""
    judge_id: str = ""
    text: str = ""
    opinion_type: str = "other"
    related_chapters: list[str] = field(default_factory=list)
    requirement: str = ""
    answer: str = ""
    decision: str = ""
    not_revise_reason: str = ""
    asked_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "judge_id": self.judge_id,
            "text": self.text,
            "text_chars": len(self.text),
            "text_sha256": sha256_text(self.text),
            "opinion_type": self.opinion_type,
            "opinion_type_label": OPINION_TYPE_LABELS.get(
                self.opinion_type, OPINION_TYPE_LABELS["other"]),
            "related_chapters": list(self.related_chapters),
            "requirement": self.requirement,
            "answer": self.answer,
            "answer_chars": len(self.answer),
            "decision": self.decision,
            "not_revise_reason": self.not_revise_reason,
            "asked_at": self.asked_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommitteeQuestion":
        data = _as_mapping(payload)
        opinion_type = _as_text(data.get("opinion_type")).strip().casefold()
        if opinion_type not in OPINION_TYPES:
            opinion_type = "other"
        decision = _as_text(data.get("decision")).strip().casefold()
        if decision not in ALLOWED_DECISIONS:
            decision = ""
        return cls(
            question_id=_as_text(data.get("question_id")).strip(),
            judge_id=_as_text(data.get("judge_id")).strip(),
            text=normalize_space(data.get("text")),
            opinion_type=opinion_type,
            related_chapters=_as_text_list(data.get("related_chapters")),
            requirement=normalize_space(data.get("requirement")),
            answer=normalize_space(data.get("answer")),
            decision=decision,
            not_revise_reason=normalize_space(data.get("not_revise_reason")),
            asked_at=_as_text(data.get("asked_at")).strip(),
        )


@dataclass
class RevisionRecord:
    """针对一条评委修订要求所做的实际修改。"""

    revision_id: str = ""
    question_id: str = ""
    requirement: str = ""
    section_id: str = ""
    anchor: str = ""
    change_summary: str = ""
    revised_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "question_id": self.question_id,
            "requirement": self.requirement,
            "section_id": self.section_id,
            "anchor": self.anchor,
            "anchor_sha256": sha256_text(self.anchor),
            "change_summary": self.change_summary,
            "revised_at": self.revised_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionRecord":
        data = _as_mapping(payload)
        return cls(
            revision_id=_as_text(data.get("revision_id")).strip(),
            question_id=_as_text(data.get("question_id")).strip(),
            requirement=normalize_space(data.get("requirement")),
            section_id=_as_text(data.get("section_id")).strip(),
            anchor=normalize_space(data.get("anchor")),
            change_summary=normalize_space(data.get("change_summary")),
            revised_at=_as_text(data.get("revised_at")).strip(),
        )


@dataclass
class MockLeftover:
    """模拟答辩（099）遗留的一条未闭环义务。"""

    leftover_id: str = ""
    source_question_id: str = ""
    summary: str = ""
    disposition: str = ""
    section_id: str = ""
    anchor: str = ""
    note: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "leftover_id": self.leftover_id,
            "source_question_id": self.source_question_id,
            "summary": self.summary,
            "disposition": self.disposition,
            "disposition_label": DISPOSITION_LABELS.get(
                self.disposition, "未登记处置"),
            "section_id": self.section_id,
            "anchor": self.anchor,
            "anchor_sha256": sha256_text(self.anchor),
            "note": self.note,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MockLeftover":
        data = _as_mapping(payload)
        disposition = _as_text(data.get("disposition")).strip().casefold()
        if disposition not in ALLOWED_DISPOSITIONS:
            disposition = ""
        return cls(
            leftover_id=_as_text(data.get("leftover_id")).strip(),
            source_question_id=_as_text(
                data.get("source_question_id")).strip(),
            summary=normalize_space(data.get("summary")),
            disposition=disposition,
            section_id=_as_text(data.get("section_id")).strip(),
            anchor=normalize_space(data.get("anchor")),
            note=normalize_space(data.get("note")),
            source=normalize_space(data.get("source")),
        )


@dataclass
class SubmissionRecord:
    """本次学位论文终稿提交记录（研究者录入的事实）。"""

    system: str = ""
    system_ref: str = ""
    manuscript_number: str = ""
    version: tuple[int, ...] = ()
    version_raw: str = ""
    submitted_at: str = ""
    operator: str = ""
    receipt_note: str = ""
    status: str = SUBMISSION_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "system": self.system,
            "system_ref": self.system_ref,
            "manuscript_number": self.manuscript_number,
            "version": version_text(self.version),
            "version_raw": self.version_raw,
            "submitted_at": self.submitted_at,
            "operator": self.operator,
            "receipt_note": self.receipt_note,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SubmissionRecord":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        if not version_raw:
            version_raw = _as_text(data.get("version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else ()
        except ArchiveRecordError:
            version = ()
        status = _as_text(data.get("status")).strip().casefold()
        if status not in ALLOWED_SUBMISSION_STATUS:
            status = SUBMISSION_PENDING
        return cls(
            system=normalize_space(data.get("system")),
            system_ref=_as_text(data.get("system_ref")).strip(),
            manuscript_number=_as_text(
                data.get("manuscript_number")).strip(),
            version=version,
            version_raw=version_raw,
            submitted_at=_as_text(data.get("submitted_at")).strip(),
            operator=normalize_space(data.get("operator")),
            receipt_note=normalize_space(data.get("receipt_note")),
            status=status,
        )

    def is_submitted(self) -> bool:
        """是否已登记为真实提交（状态 submitted 且提交时间非空）。"""
        return (self.status == SUBMISSION_SUBMITTED
                and bool(self.submitted_at))


@dataclass
class PriorSubmission:
    """历史上的一次终稿提交记录（用于版本单调与编号唯一核对）。"""

    version: tuple[int, ...] = ()
    version_raw: str = ""
    submitted_at: str = ""
    manuscript_number: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": version_text(self.version),
            "version_raw": self.version_raw,
            "submitted_at": self.submitted_at,
            "manuscript_number": self.manuscript_number,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PriorSubmission":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        if not version_raw:
            version_raw = _as_text(data.get("version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else ()
        except ArchiveRecordError:
            version = ()
        return cls(
            version=version,
            version_raw=version_raw,
            submitted_at=_as_text(data.get("submitted_at")).strip(),
            manuscript_number=_as_text(
                data.get("manuscript_number")).strip(),
            note=normalize_space(data.get("note")),
        )


@dataclass
class FileEntry:
    """随终稿提交的一份文件。content 为录入正文，供程序独立复算摘要。"""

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
class QuestionLedgerRow:
    """答辩记录表中的一行：一条评委提问的逐条登记结论。"""

    question_id: str = ""
    judge_id: str = ""
    judge_name: str = ""
    question_text: str = ""
    opinion_type: str = "other"
    related_chapters: list[str] = field(default_factory=list)
    requirement: str = ""
    answer: str = ""
    decision: str = ""
    not_revise_reason: str = ""
    revision_ids: list[str] = field(default_factory=list)
    closure_state: str = CLOSURE_PENDING
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "judge_id": self.judge_id,
            "judge_name": self.judge_name,
            "question_text": self.question_text,
            "opinion_type": self.opinion_type,
            "opinion_type_label": OPINION_TYPE_LABELS.get(
                self.opinion_type, OPINION_TYPE_LABELS["other"]),
            "related_chapters": list(self.related_chapters),
            "requirement": self.requirement,
            "answer": self.answer,
            "decision": self.decision,
            "not_revise_reason": self.not_revise_reason,
            "revision_ids": list(self.revision_ids),
            "revision_total": len(self.revision_ids),
            "closure_state": self.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                self.closure_state, self.closure_state),
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "QuestionLedgerRow":
        data = _as_mapping(payload)
        return cls(
            question_id=_as_text(data.get("question_id")),
            judge_id=_as_text(data.get("judge_id")),
            judge_name=_as_text(data.get("judge_name")),
            question_text=_as_text(data.get("question_text")),
            opinion_type=_as_text(data.get("opinion_type")) or "other",
            related_chapters=_as_text_list(data.get("related_chapters")),
            requirement=_as_text(data.get("requirement")),
            answer=_as_text(data.get("answer")),
            decision=_as_text(data.get("decision")),
            not_revise_reason=_as_text(data.get("not_revise_reason")),
            revision_ids=_as_text_list(data.get("revision_ids")),
            closure_state=_as_text(data.get("closure_state"))
            or CLOSURE_PENDING,
            detail=_as_text(data.get("detail")),
        )


@dataclass
class RevisionClosureRow:
    """修订闭环表中的一行：一条修订要求在终稿中的定位结论。"""

    revision_id: str = ""
    question_id: str = ""
    requirement: str = ""
    section_id: str = ""
    anchor: str = ""
    change_summary: str = ""
    locate_status: str = LOCATE_UNMATCHED
    located_section_id: str = ""
    question_known: bool = False
    section_known: bool = False
    closure_state: str = CLOSURE_PENDING
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "question_id": self.question_id,
            "requirement": self.requirement,
            "section_id": self.section_id,
            "anchor": self.anchor,
            "change_summary": self.change_summary,
            "locate_status": self.locate_status,
            "locate_label": LOCATE_LABELS.get(
                self.locate_status, self.locate_status),
            "located_section_id": self.located_section_id,
            "question_known": self.question_known,
            "section_known": self.section_known,
            "closure_state": self.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                self.closure_state, self.closure_state),
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionClosureRow":
        data = _as_mapping(payload)
        return cls(
            revision_id=_as_text(data.get("revision_id")),
            question_id=_as_text(data.get("question_id")),
            requirement=_as_text(data.get("requirement")),
            section_id=_as_text(data.get("section_id")),
            anchor=_as_text(data.get("anchor")),
            change_summary=_as_text(data.get("change_summary")),
            locate_status=_as_text(data.get("locate_status"))
            or LOCATE_UNMATCHED,
            located_section_id=_as_text(data.get("located_section_id")),
            question_known=_as_bool(data.get("question_known"), default=False),
            section_known=_as_bool(data.get("section_known"), default=False),
            closure_state=_as_text(data.get("closure_state"))
            or CLOSURE_PENDING,
            detail=_as_text(data.get("detail")),
        )


@dataclass
class LeftoverClosureRow:
    """遗留项处置表中的一行：一条模拟答辩遗留义务的处置结论。"""

    leftover_id: str = ""
    source_question_id: str = ""
    summary: str = ""
    disposition: str = ""
    section_id: str = ""
    anchor: str = ""
    note: str = ""
    locate_status: str = LOCATE_UNMATCHED
    located_section_id: str = ""
    closure_state: str = CLOSURE_PENDING
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "leftover_id": self.leftover_id,
            "source_question_id": self.source_question_id,
            "summary": self.summary,
            "disposition": self.disposition,
            "disposition_label": DISPOSITION_LABELS.get(
                self.disposition, "未登记处置"),
            "section_id": self.section_id,
            "anchor": self.anchor,
            "note": self.note,
            "locate_status": self.locate_status,
            "locate_label": LOCATE_LABELS.get(
                self.locate_status, self.locate_status),
            "located_section_id": self.located_section_id,
            "closure_state": self.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                self.closure_state, self.closure_state),
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LeftoverClosureRow":
        data = _as_mapping(payload)
        return cls(
            leftover_id=_as_text(data.get("leftover_id")),
            source_question_id=_as_text(data.get("source_question_id")),
            summary=_as_text(data.get("summary")),
            disposition=_as_text(data.get("disposition")),
            section_id=_as_text(data.get("section_id")),
            anchor=_as_text(data.get("anchor")),
            note=_as_text(data.get("note")),
            locate_status=_as_text(data.get("locate_status"))
            or LOCATE_UNMATCHED,
            located_section_id=_as_text(data.get("located_section_id")),
            closure_state=_as_text(data.get("closure_state"))
            or CLOSURE_PENDING,
            detail=_as_text(data.get("detail")),
        )


@dataclass
class ArchiveCheck:
    """终稿提交归档的核对结论。"""

    version: tuple[int, ...] = ()
    version_raw: str = ""
    version_monotonic: bool = False
    highest_prior_version: tuple[int, ...] = ()
    number_present: bool = False
    number_unique: bool = False
    number_status: str = STATUS_MISSING
    duplicate_numbers: list[str] = field(default_factory=list)
    submitted_at_present: bool = False
    not_before_defense: bool = False
    not_before_finalization: bool = False
    system_present: bool = False
    system_ref_present: bool = False
    pending_fields: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    status: str = STATUS_PENDING

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": version_text(self.version),
            "version_raw": self.version_raw,
            "version_monotonic": self.version_monotonic,
            "highest_prior_version": version_text(self.highest_prior_version),
            "number_present": self.number_present,
            "number_unique": self.number_unique,
            "number_status": self.number_status,
            "duplicate_numbers": list(self.duplicate_numbers),
            "submitted_at_present": self.submitted_at_present,
            "not_before_defense": self.not_before_defense,
            "not_before_finalization": self.not_before_finalization,
            "system_present": self.system_present,
            "system_ref_present": self.system_ref_present,
            "pending_fields": list(self.pending_fields),
            "issues": list(self.issues),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ArchiveCheck":
        data = _as_mapping(payload)
        version_raw = _as_text(data.get("version_raw")).strip()
        highest_raw = _as_text(data.get("highest_prior_version")).strip()
        try:
            version = parse_version(version_raw) if version_raw else ()
        except ArchiveRecordError:
            version = ()
        try:
            highest = parse_version(highest_raw) if highest_raw else ()
        except ArchiveRecordError:
            highest = ()
        return cls(
            version=version,
            version_raw=version_raw,
            highest_prior_version=highest,
            version_monotonic=_as_bool(data.get("version_monotonic"),
                                       default=False),
            number_present=_as_bool(data.get("number_present"), default=False),
            number_unique=_as_bool(data.get("number_unique"), default=False),
            number_status=_as_text(data.get("number_status")) or STATUS_MISSING,
            duplicate_numbers=_as_text_list(data.get("duplicate_numbers")),
            submitted_at_present=_as_bool(data.get("submitted_at_present"),
                                          default=False),
            not_before_defense=_as_bool(data.get("not_before_defense"),
                                        default=False),
            not_before_finalization=_as_bool(
                data.get("not_before_finalization"), default=False),
            system_present=_as_bool(data.get("system_present"), default=False),
            system_ref_present=_as_bool(data.get("system_ref_present"),
                                        default=False),
            pending_fields=_as_text_list(data.get("pending_fields")),
            issues=_as_text_list(data.get("issues")),
            status=_as_text(data.get("status")) or STATUS_PENDING,
        )


@dataclass
class ManifestCheck:
    """一份文件的清单复算结论。"""

    name: str = ""
    role: str = ""
    declared_sha256: str = ""
    recomputed_sha256: str = ""
    declared_size: int = 0
    recomputed_size: int = 0
    sha256_match: bool = False
    size_match: bool = False
    required_role: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "declared_sha256": self.declared_sha256,
            "recomputed_sha256": self.recomputed_sha256,
            "declared_size": self.declared_size,
            "recomputed_size": self.recomputed_size,
            "sha256_match": self.sha256_match,
            "size_match": self.size_match,
            "required_role": self.required_role,
            "issues": list(self.issues),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ManifestCheck":
        data = _as_mapping(payload)
        return cls(
            name=_as_text(data.get("name")),
            role=_as_text(data.get("role")),
            declared_sha256=_as_text(data.get("declared_sha256")),
            recomputed_sha256=_as_text(data.get("recomputed_sha256")),
            declared_size=_as_int(data.get("declared_size"), 0),
            recomputed_size=_as_int(data.get("recomputed_size"), 0),
            sha256_match=_as_bool(data.get("sha256_match"), default=False),
            size_match=_as_bool(data.get("size_match"), default=False),
            required_role=_as_bool(data.get("required_role"), default=False),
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
            "byte_length": len(self.payload),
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
            "payload_sha256": hashlib.sha256(self.payload).hexdigest(),
        }

    @property
    def byte_length(self) -> int:
        """PDF 字节长度。"""
        return len(self.payload)


@dataclass
class FinalDefenseBundle:
    """步骤 100 的全部计算结果集合（由输入与上游产物推出）。"""

    thesis: ThesisDoc = field(default_factory=ThesisDoc)
    panel: list[CommitteeMember] = field(default_factory=list)
    questions: list[CommitteeQuestion] = field(default_factory=list)
    revisions: list[RevisionRecord] = field(default_factory=list)
    leftovers: list[MockLeftover] = field(default_factory=list)
    submission: SubmissionRecord = field(default_factory=SubmissionRecord)
    priors: list[PriorSubmission] = field(default_factory=list)
    files: list[FileEntry] = field(default_factory=list)
    ledger: list[QuestionLedgerRow] = field(default_factory=list)
    revision_rows: list[RevisionClosureRow] = field(default_factory=list)
    leftover_rows: list[LeftoverClosureRow] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    archive: ArchiveCheck = field(default_factory=ArchiveCheck)
    manifest_checks: list[ManifestCheck] = field(default_factory=list)
    submission_chain: list[dict[str, Any]] = field(default_factory=list)
    chain_verification: dict[str, Any] = field(default_factory=dict)
    manifest_cross: dict[str, Any] = field(default_factory=dict)
    upstream_simulation: dict[str, Any] = field(default_factory=dict)
    upstream_draft: dict[str, Any] = field(default_factory=dict)
    upstream_leftover_check: dict[str, Any] = field(default_factory=dict)
    upstream_chapter_coverage: dict[str, Any] = field(default_factory=dict)
    minutes_total: int = 0
    defended_at: str = ""
    venue: str = ""
    human_gate_state: str = HUMAN_AWAITING
    human_confirmed_by: str = ""
    human_confirmed_at: str = ""
    human_note: str = ""
    data_origin: str = DATA_ORIGIN_REAL
    mode: str = "real"
    generated_at: str = ""
    synthetic: bool = False
    notice: str = ""
    issues: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    overall_state: str = STATE_NEEDS_REWORK

    def closed_question_total(self) -> int:
        """已闭环的提问条数。"""
        return sum(1 for row in self.ledger
                   if row.closure_state in CLOSED_CLOSURE_STATES)

    def unclosed_question_ids(self) -> list[str]:
        """未闭环的提问编号。"""
        return [row.question_id for row in self.ledger
                if row.closure_state not in CLOSED_CLOSURE_STATES]

    def closed_revision_total(self) -> int:
        """已闭环的修订条数。"""
        return sum(1 for row in self.revision_rows
                   if row.closure_state in CLOSED_CLOSURE_STATES)

    def closed_leftover_total(self) -> int:
        """已闭环的遗留项条数。"""
        return sum(1 for row in self.leftover_rows
                   if row.closure_state in CLOSED_CLOSURE_STATES)


# ---------------------------------------------------------------------------
# 5. 输入解析：把录入材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_sections(raw: Any) -> list[ThesisSection]:
    """解析终稿章节；缺编号、缺标题、正文为空或编号重复一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ThesisStructureError("论文终稿章节列表为空，无法做修订定位")
    sections: list[ThesisSection] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ThesisStructureError(
                f"第 {index + 1} 个章节不是对象（收到 {type(item).__name__}）")
        section = ThesisSection.from_dict(item)
        section.order = index + 1
        if not section.section_id:
            raise ThesisStructureError(f"第 {index + 1} 个章节缺少 section_id")
        if not section.title:
            raise ThesisStructureError(f"第 {index + 1} 个章节缺少 title")
        if not section.body.strip():
            raise ThesisStructureError(
                f"第 {index + 1} 个章节 {section.section_id} 正文为空，"
                "无法作为修订定位的基准")
        if section.section_id in seen:
            raise ThesisStructureError(
                f"章节编号重复：{section.section_id}")
        seen.add(section.section_id)
        sections.append(section)
    return sections


def parse_panel(raw: Any) -> list[CommitteeMember]:
    """解析答辩委员会名单；缺评委编号或姓名一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise CommitteeRecordError("答辩委员会名单为空，无法逐条归属提问")
    members: list[CommitteeMember] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise CommitteeRecordError(
                f"第 {index + 1} 位评委不是对象（收到 {type(item).__name__}）")
        member = CommitteeMember.from_dict(item)
        if not member.judge_id:
            raise CommitteeRecordError(f"第 {index + 1} 位评委缺少 judge_id")
        if not member.name:
            raise CommitteeRecordError(
                f"评委 {member.judge_id} 缺少姓名，无法逐条记录提问人")
        if member.judge_id in seen:
            raise CommitteeRecordError(f"评委编号重复：{member.judge_id}")
        seen.add(member.judge_id)
        members.append(member)
    return members


def parse_questions(raw: Any) -> list[CommitteeQuestion]:
    """解析评委提问记录；缺编号、缺提问文本、编号重复一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise CommitteeRecordError("评委提问列表为空，无法做到逐条记录")
    questions: list[CommitteeQuestion] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise CommitteeRecordError(
                f"第 {index + 1} 条提问不是对象（收到 {type(item).__name__}）")
        question = CommitteeQuestion.from_dict(item)
        if not question.question_id:
            raise CommitteeRecordError(f"第 {index + 1} 条提问缺少 question_id")
        if question.question_id in seen:
            raise CommitteeRecordError(
                f"提问编号重复：{question.question_id}")
        seen.add(question.question_id)
        if not question.text:
            raise CommitteeRecordError(
                f"提问 {question.question_id} 缺少提问正文")
        if not question.judge_id:
            raise CommitteeRecordError(
                f"提问 {question.question_id} 缺少提问评委编号")
        questions.append(question)
    return questions


def parse_revisions(raw: Any) -> list[RevisionRecord]:
    """解析修订记录；缺编号、缺锚点、编号重复一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise RevisionClosureError("修订记录列表为空，无法做修订项闭环核对")
    revisions: list[RevisionRecord] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise RevisionClosureError(
                f"第 {index + 1} 条修订不是对象（收到 {type(item).__name__}）")
        revision = RevisionRecord.from_dict(item)
        if not revision.revision_id:
            raise RevisionClosureError(f"第 {index + 1} 条修订缺少 revision_id")
        if revision.revision_id in seen:
            raise RevisionClosureError(
                f"修订编号重复：{revision.revision_id}")
        seen.add(revision.revision_id)
        if not revision.question_id:
            raise RevisionClosureError(
                f"修订 {revision.revision_id} 缺少 question_id，"
                "无法挂接到评委提问")
        if not revision.anchor:
            raise RevisionClosureError(
                f"修订 {revision.revision_id} 缺少 anchor，无法在终稿中定位")
        revisions.append(revision)
    return revisions


def parse_leftovers(raw: Any) -> list[MockLeftover]:
    """解析模拟答辩遗留项；缺编号或缺摘要一律抛错。"""
    items = _as_sequence(raw)
    leftovers: list[MockLeftover] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise FinalDefenseSchemaError(
                f"第 {index + 1} 条遗留项不是对象（收到 {type(item).__name__}）")
        leftover = MockLeftover.from_dict(item)
        if not leftover.leftover_id:
            raise FinalDefenseSchemaError(
                f"第 {index + 1} 条遗留项缺少 leftover_id")
        if leftover.leftover_id in seen:
            raise FinalDefenseSchemaError(
                f"遗留项编号重复：{leftover.leftover_id}")
        seen.add(leftover.leftover_id)
        if not leftover.summary:
            raise FinalDefenseSchemaError(
                f"遗留项 {leftover.leftover_id} 缺少 summary")
        leftovers.append(leftover)
    return leftovers


def parse_files(raw: Any) -> list[FileEntry]:
    """解析随终稿提交的文件清单；重名、缺正文一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ManifestConsistencyError("文件清单为空，无法做摘要独立复算")
    files: list[FileEntry] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ManifestConsistencyError(
                f"第 {index + 1} 份文件不是对象（收到 {type(item).__name__}）")
        entry = FileEntry.from_dict(item)
        if not entry.name:
            raise ManifestConsistencyError(f"第 {index + 1} 份文件缺少 name")
        if entry.name in seen:
            raise ManifestConsistencyError(f"文件清单存在重名：{entry.name}")
        seen.add(entry.name)
        if not entry.content:
            raise ManifestConsistencyError(
                f"文件 {entry.name} 没有录入正文，无法独立复算 SHA-256")
        files.append(entry)
    roles = {entry.role for entry in files}
    missing_roles = [role for role in REQUIRED_MANIFEST_ROLES
                     if role not in roles]
    if missing_roles:
        raise ManifestConsistencyError(
            "文件清单缺少必需角色：" + ", ".join(missing_roles))
    return files


def parse_submission(payload: Mapping[str, Any]) -> SubmissionRecord:
    """解析终稿提交记录。"""
    data = _as_mapping(payload)
    record = SubmissionRecord.from_dict(data)
    if not record.system:
        raise ArchiveRecordError("提交记录缺少 system（学校学位系统名称）")
    if record.version_raw and not record.version:
        raise ArchiveRecordError(
            f"提交记录的版本号无法解析：{record.version_raw!r}")
    return record


def parse_priors(raw: Any) -> list[PriorSubmission]:
    """解析历史终稿提交记录；版本号无法解析一律抛错。"""
    items = _as_sequence(raw)
    priors: list[PriorSubmission] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ArchiveRecordError(
                f"第 {index + 1} 条历史提交不是对象"
                f"（收到 {type(item).__name__}）")
        prior = PriorSubmission.from_dict(item)
        if prior.version_raw and not prior.version:
            raise ArchiveRecordError(
                f"历史提交版本号无法解析：{prior.version_raw!r}")
        priors.append(prior)
    return priors


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型，缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise FinalDefenseSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    thesis_raw = _as_mapping(data.get("thesis"))
    sections = parse_sections(thesis_raw.get("chapters"))
    thesis = ThesisDoc.from_dict(thesis_raw)
    thesis.sections = sections
    if not thesis.title:
        raise FinalDefenseSchemaError("论文终稿缺少 title")
    if not thesis.version:
        raise FinalDefenseSchemaError("论文终稿缺少可解析的 version")
    defense_raw = _as_mapping(data.get("defense"))
    minutes_total = _as_int(defense_raw.get("minutes_total"), -1)
    if minutes_total < 0:
        raise CommitteeRecordError(
            "答辩记录缺少 minutes_total（会议纪要登记的提问总数），"
            "无法做提问条数差集核对")
    panel = parse_panel(defense_raw.get("panel"))
    questions = parse_questions(defense_raw.get("questions"))
    revisions = parse_revisions(data.get("revisions"))
    leftovers = parse_leftovers(data.get("mock_defense_leftovers"))
    files = parse_files(data.get("file_manifest"))
    submission = parse_submission(_as_mapping(data.get("submission")))
    priors = parse_priors(data.get("prior_submissions"))
    human = _as_mapping(data.get("human_confirmation"))
    human_state = _as_text(human.get("status")).strip().casefold()
    if human_state not in (HUMAN_CONFIRMED, HUMAN_AWAITING):
        human_state = HUMAN_AWAITING
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "thesis": thesis,
        "defended_at": _as_text(defense_raw.get("defended_at")).strip(),
        "venue": normalize_space(defense_raw.get("venue")),
        "minutes_total": minutes_total,
        "panel": panel,
        "questions": questions,
        "revisions": revisions,
        "leftovers": leftovers,
        "files": files,
        "submission": submission,
        "priors": priors,
        "human_gate_state": human_state,
        "human_confirmed_by": normalize_space(human.get("confirmed_by")),
        "human_confirmed_at": _as_text(human.get("confirmed_at")).strip(),
        "human_note": normalize_space(human.get("note")),
    }


# ---------------------------------------------------------------------------
# 6. 核心算法一：评委问题逐条记录与差集核对
# ---------------------------------------------------------------------------


def build_question_ledger(
        questions: Sequence[CommitteeQuestion],
        panel: Sequence[CommitteeMember],
        revisions: Sequence[RevisionRecord]) -> tuple[list[QuestionLedgerRow],
                                                      list[str]]:
    """把每条评委提问转成一条记录行，并给出逐条闭环状态。

    闭环口径：
        * 决定为「修订」时，必须至少有一条修订记录挂在该提问下；
        * 决定为「不修订」时，必须登记明确的不修订理由；
        * 答复缺失时一律降级为待补充，不按「已闭环」计数。
    """
    members = {member.judge_id: member for member in panel}
    rows: list[QuestionLedgerRow] = []
    issues: list[str] = []
    for question in questions:
        member = members.get(question.judge_id)
        judge_name = member.name if member is not None else ""
        if member is None:
            issues.append(f"提问 {question.question_id} 指向的评委 "
                          f"{question.judge_id} 不在答辩委员会名单中")
        matched = [item.revision_id for item in revisions
                   if item.question_id == question.question_id]
        answer_present = bool(question.answer)
        if not answer_present:
            issues.append(f"提问 {question.question_id} 尚未登记答辩答复")
        if question.decision == DECISION_REVISE:
            if matched:
                state = CLOSURE_CLOSED_BY_REVISION
                detail = "已由修订 " + "、".join(matched) + " 落实"
            else:
                state = CLOSURE_INVALID
                detail = "评委决定为修订，但没有任何修订记录与之对应"
                issues.append(f"提问 {question.question_id} 的修订要求"
                              "尚无对应修订记录")
        elif question.decision == DECISION_NOT_REVISE:
            if question.not_revise_reason:
                state = CLOSURE_CLOSED_BY_REASON
                detail = "已登记明确的不修订理由"
            else:
                state = CLOSURE_PENDING
                detail = "评委决定为不修订，但未给出理由"
                issues.append(f"提问 {question.question_id} 缺少不修订理由")
        else:
            state = CLOSURE_PENDING
            detail = "评委决定尚未登记"
            issues.append(f"提问 {question.question_id} 未登记评委决定")
        if not answer_present and state in CLOSED_CLOSURE_STATES:
            state = CLOSURE_PENDING
            detail = detail + "；但答辩答复缺失，降级为待补充"
        rows.append(QuestionLedgerRow(
            question_id=question.question_id,
            judge_id=question.judge_id,
            judge_name=judge_name,
            question_text=question.text,
            opinion_type=question.opinion_type,
            related_chapters=list(question.related_chapters),
            requirement=question.requirement,
            answer=question.answer,
            decision=question.decision,
            not_revise_reason=question.not_revise_reason,
            revision_ids=matched,
            closure_state=state,
            detail=detail,
        ))
    return rows, issues


def question_coverage(ledger: Sequence[QuestionLedgerRow],
                      minutes_total: int) -> dict[str, Any]:
    """提问条数与会议纪要口径的差集核对。

    ``minutes_total`` 是答辩会议纪要登记的提问总数；本步记录条数与之的
    **差集必须为空**——少记即漏记，多记则说明记录口径与纪要不一致。
    """
    recorded = len(ledger)
    closed = sum(1 for row in ledger
                 if row.closure_state in CLOSED_CLOSURE_STATES)
    pending = sum(1 for row in ledger
                  if row.closure_state == CLOSURE_PENDING)
    invalid = sum(1 for row in ledger
                  if row.closure_state == CLOSURE_INVALID)
    missing = max(0, minutes_total - recorded)
    extra = max(0, recorded - minutes_total)
    difference_ids = [row.question_id for row in ledger
                      if row.closure_state not in CLOSED_CLOSURE_STATES]
    return {
        "minutes_total": minutes_total,
        "recorded_total": recorded,
        "closed_total": closed,
        "pending_total": pending,
        "invalid_total": invalid,
        "missing_total": missing,
        "extra_total": extra,
        "difference_total": missing + extra,
        "difference_ids": difference_ids,
        "closure_ratio": _round(_ratio(closed, recorded)),
        "consistent": missing == 0 and extra == 0,
        "detail": (f"会议纪要登记 {minutes_total} 问，本步记录 {recorded} 问，"
                   f"其中已闭环 {closed} 问，差集 {missing + extra} 条"),
    }


# ---------------------------------------------------------------------------
# 7. 核心算法二：修订项闭环（字符串锚点定位）
# ---------------------------------------------------------------------------


def locate_anchor(anchor: Any, section_id: Any,
                  sections: Sequence[ThesisSection]
                  ) -> tuple[str, str, str]:
    """在终稿中定位一条修订的实际修改位置。

    判定顺序（先精确后宽松）：
        1. 章节编号完全一致 → ``matched_section_id``；
        2. 章节序号完全一致 → ``matched_section_number``；
        3. 章节标题归一化后一致或高度近似 → ``matched_section_title``；
        4. 锚点文本出现在某章正文中 → ``matched_anchor_text``；
        5. 以上皆不成立 → ``unmatched``（该修订在终稿中定位不到）。

    返回 (定位状态, 命中的章节编号, 可复核依据)。
    """
    raw = normalize_space(anchor)
    if not raw:
        return (LOCATE_EMPTY, "", "锚点为空，无法在终稿中定位")
    folded = fold_unicode(raw).casefold()
    declared_section = _as_text(section_id).strip()

    for section in sections:
        if section.section_id.casefold() == folded:
            return (LOCATE_SECTION_ID, section.section_id,
                    f"章节编号 {section.section_id} 在终稿中存在")
    for section in sections:
        if section.number and section.number.casefold() == folded:
            return (LOCATE_SECTION_NUMBER, section.section_id,
                    f"章节序号 {section.number} 对应终稿章节 "
                    f"{section.section_id}")

    title_key = normalize_title(raw)
    if title_key:
        for section in sections:
            if normalize_title(section.title) == title_key:
                return (LOCATE_SECTION_TITLE, section.section_id,
                        f"章节标题归一化后与 {section.section_id} 一致")
        best: ThesisSection | None = None
        best_score = 0.0
        for section in sections:
            score = jaro_winkler(title_key, section.normalized_title())
            if score > best_score:
                best = section
                best_score = score
        if best is not None and best_score >= TITLE_MATCH_THRESHOLD:
            return (LOCATE_SECTION_TITLE, best.section_id,
                    f"章节标题与 {best.section_id} 的相似度为 "
                    f"{best_score:.4f}")

    compact_anchor = compact_text(raw)
    if compact_anchor:
        for section in sections:
            if compact_anchor in compact_text(section.body):
                return (LOCATE_ANCHOR_TEXT, section.section_id,
                        "锚点文本出现在该章节正文中")
        for section in sections:
            if compact_anchor in compact_text(section.title):
                return (LOCATE_ANCHOR_TEXT, section.section_id,
                        "锚点文本出现在该章节标题中")

    scope = f"（声明章节 {declared_section}）" if declared_section else ""
    return (LOCATE_UNMATCHED, "",
            f"锚点 {raw!r} {scope}在终稿的章节编号、序号、标题与正文中"
            "均未找到")


def build_revision_closure(revisions: Sequence[RevisionRecord],
                            sections: Sequence[ThesisSection],
                            questions: Sequence[CommitteeQuestion]
                            ) -> tuple[list[RevisionClosureRow], list[str]]:
    """逐条核对修订要求是否在终稿中定位到实际修改。"""
    known_questions = {item.question_id for item in questions}
    known_sections = {section.section_id for section in sections}
    rows: list[RevisionClosureRow] = []
    issues: list[str] = []
    for revision in revisions:
        status, located, detail = locate_anchor(
            revision.anchor, revision.section_id, sections)
        question_known = revision.question_id in known_questions
        section_known = (not revision.section_id
                         or revision.section_id in known_sections)
        if not question_known:
            issues.append(f"修订 {revision.revision_id} 挂接到不存在的提问 "
                          f"{revision.question_id}")
        if not section_known:
            issues.append(f"修订 {revision.revision_id} 指向不存在的章节 "
                          f"{revision.section_id}")
        matched = status in (LOCATE_SECTION_ID, LOCATE_SECTION_NUMBER,
                             LOCATE_SECTION_TITLE, LOCATE_ANCHOR_TEXT)
        if matched and question_known and section_known:
            state = CLOSURE_CLOSED_BY_REVISION
            detail = "已定位到终稿实际修改；" + detail
        elif not matched:
            state = CLOSURE_INVALID
            detail = "未在终稿中定位到实际修改；" + detail
            issues.append(f"修订 {revision.revision_id} 未能在终稿中定位")
        else:
            state = CLOSURE_INVALID
        rows.append(RevisionClosureRow(
            revision_id=revision.revision_id,
            question_id=revision.question_id,
            requirement=revision.requirement,
            section_id=revision.section_id,
            anchor=revision.anchor,
            change_summary=revision.change_summary,
            locate_status=status,
            located_section_id=located,
            question_known=question_known,
            section_known=section_known,
            closure_state=state,
            detail=detail,
        ))
    return rows, issues


# ---------------------------------------------------------------------------
# 8. 核心算法三：模拟答辩遗留项消化
# ---------------------------------------------------------------------------


def build_leftover_closure(leftovers: Sequence[MockLeftover],
                           sections: Sequence[ThesisSection],
                           ) -> tuple[list[LeftoverClosureRow], list[str]]:
    """核对每条模拟答辩遗留义务是否已在终稿中消化或明确转入终稿。

    * ``absorbed`` / ``transferred``：必须给出可在终稿中定位的锚点，
      定位不到即判未闭环；
    * ``deferred``：允许登记暂缓理由，但该条仍记为未闭环，不得算作通过。
    """
    rows: list[LeftoverClosureRow] = []
    issues: list[str] = []
    for leftover in leftovers:
        if not leftover.disposition:
            state = CLOSURE_INVALID
            status = LOCATE_EMPTY
            located = ""
            detail = "未登记处置方式，既未消化也未转入终稿"
            issues.append(f"遗留项 {leftover.leftover_id} 未登记处置方式")
        elif leftover.disposition == DISPOSITION_DEFERRED:
            state = CLOSURE_PENDING
            status = LOCATE_EMPTY
            located = ""
            detail = ("已登记暂缓理由，但尚未在终稿中消化或转入："
                      + (leftover.note or "未给出暂缓理由"))
            if not leftover.note:
                state = CLOSURE_INVALID
                issues.append(f"遗留项 {leftover.leftover_id} 暂缓但未给出理由")
        else:
            status, located, detail = locate_anchor(
                leftover.anchor, leftover.section_id, sections)
            matched = status in (LOCATE_SECTION_ID, LOCATE_SECTION_NUMBER,
                                 LOCATE_SECTION_TITLE, LOCATE_ANCHOR_TEXT)
            if matched:
                state = CLOSURE_CLOSED_BY_REVISION
                detail = ("已在终稿中定位到对应段落；" + detail)
            else:
                state = CLOSURE_INVALID
                detail = ("未能在终稿中定位到承接该遗留项的段落；" + detail)
                issues.append(f"遗留项 {leftover.leftover_id} "
                              "未在终稿中定位到承接段落")
        rows.append(LeftoverClosureRow(
            leftover_id=leftover.leftover_id,
            source_question_id=leftover.source_question_id,
            summary=leftover.summary,
            disposition=leftover.disposition,
            section_id=leftover.section_id,
            anchor=leftover.anchor,
            note=leftover.note,
            locate_status=status,
            located_section_id=located,
            closure_state=state,
            detail=detail,
        ))
    return rows, issues


def cross_check_upstream_leftovers(
        upstream: Mapping[str, Any],
        leftovers: Sequence[MockLeftover]) -> dict[str, Any]:
    """把 099 的未闭环义务与本步登记的遗留项逐条对照。

    上游不可用时**不判失败**——「没有可比对的基准」不等于「遗留项漏登」。
    上游可用时记录：上游未闭环义务集合、本步登记集合、两者差集，以及
    本步登记项的来源编号是否确实出现在上游义务清单里。
    """
    local_ids = [item.leftover_id for item in leftovers]
    local_sources = [item.source_question_id for item in leftovers
                     if item.source_question_id]
    if not bool(_as_mapping(upstream).get("available")):
        return {
            "verifiable": False,
            "upstream_unclosed_keys": [],
            "upstream_obligation_total": 0,
            "upstream_unclosed_total": 0,
            "local_leftover_total": len(local_ids),
            "unregistered_ids": [],
            "untraceable_source_ids": [],
            "consistent": False,
            "detail": ("上游 099 产物不可用，未做遗留项对照"
                       "（不据此判定遗留项缺失，也不据此判定通过）"),
        }
    data = _as_mapping(upstream)
    unclosed_keys = _as_text_list(data.get("unclosed_obligation_keys"))
    obligation_ids = _as_text_list(data.get("obligation_question_ids"))
    unregistered = [key for key in unclosed_keys
                    if key not in local_ids
                    and key not in local_sources]
    untraceable = [source for source in local_sources
                   if obligation_ids and source not in obligation_ids]
    return {
        "verifiable": True,
        "upstream_unclosed_keys": list(unclosed_keys),
        "upstream_obligation_total": _as_int(data.get("obligation_total"), 0),
        "upstream_unclosed_total": len(unclosed_keys),
        "local_leftover_total": len(local_ids),
        "unregistered_ids": unregistered,
        "untraceable_source_ids": untraceable,
        "consistent": not unregistered and not untraceable,
        "detail": (f"上游 099 未闭环义务 {len(unclosed_keys)} 条，"
                   f"本步登记遗留项 {len(local_ids)} 条，"
                   f"未登记 {len(unregistered)} 条，"
                   f"来源不可追溯 {len(untraceable)} 条"),
    }


# ---------------------------------------------------------------------------
# 9. 核心算法四：终稿提交并存档
# ---------------------------------------------------------------------------


def check_submission_archive(record: SubmissionRecord,
                             priors: Sequence[PriorSubmission],
                             defended_at: str,
                             finalized_at: str) -> ArchiveCheck:
    """核对终稿提交能否入档：版本单调、编号唯一、时间不早于答辩。

    * 版本号必须严格高于全部历史提交版本（版本回退即判不合规）；
    * 稿件编号在全部提交记录中唯一（重复即判不合规）；
    * 提交时间不得早于答辩时间，也不得早于终稿定稿时间；
    * 缺字段时如实记为 pending，不以任何方式推断或补填。
    """
    check = ArchiveCheck(version=record.version,
                          version_raw=record.version_raw)
    issues = check.issues

    highest: tuple[int, ...] = ()
    for prior in priors:
        if prior.version and prior.version > highest:
            highest = prior.version
    check.highest_prior_version = highest
    if not record.version:
        issues.append("本次终稿提交未登记版本号")
        check.pending_fields.append("version")
    elif highest and record.version <= highest:
        check.version_monotonic = False
        issues.append(f"版本号回退：本次为 {version_text(record.version)}，"
                      f"历史最高为 {version_text(highest)}")
    else:
        check.version_monotonic = True

    numbers = [prior.manuscript_number for prior in priors
               if prior.manuscript_number]
    if not record.manuscript_number:
        issues.append("本次终稿提交未登记稿件编号")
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

    check.system_present = bool(record.system)
    check.system_ref_present = bool(record.system_ref)
    if not record.system_ref:
        check.pending_fields.append("system_ref")
        issues.append("本次终稿提交未登记学校系统受理号")

    if not record.submitted_at:
        issues.append("本次终稿提交未登记提交时间")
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
            ("答辩", defended_at, "not_before_defense"),
            ("终稿定稿", finalized_at, "not_before_finalization")):
        if not raw:
            continue
        try:
            moment = to_utc(parse_timestamp(raw))
        except ValueError as exc:
            issues.append(f"{label}时间无法解析：{exc}")
            continue
        if submitted is None:
            setattr(check, field_name, False)
            continue
        if submitted < moment:
            issues.append(f"提交时间早于{label}时间，时序不合法")
            setattr(check, field_name, False)
        else:
            setattr(check, field_name, True)

    hard_error = any(("回退" in issue or "重复" in issue or "不合法" in issue
                       or "无法解析" in issue or "不允许" in issue)
                      for issue in issues)
    if hard_error:
        check.status = STATUS_INVALID
    elif check.pending_fields:
        check.status = STATUS_PENDING
    else:
        check.status = STATUS_OK
    return check


def build_submission_ledger(record: SubmissionRecord,
                            priors: Sequence[PriorSubmission]
                            ) -> list[dict[str, Any]]:
    """把历次终稿提交串成可复算的哈希链台账。

    每条记录的摘要 = sha256(记录字段 + 上一条的摘要)，因此任何一条被篡改
    都会使其后所有链摘要变化；链头可独立复算。
    """
    entries: list[dict[str, Any]] = []
    ordered = sorted(
        priors,
        key=lambda item: (item.version, item.submitted_at, item.manuscript_number))
    for index, prior in enumerate(ordered):
        entries.append({
            "seq": index + 1,
            "kind": "prior_submission",
            "version": version_text(prior.version),
            "manuscript_number": prior.manuscript_number,
            "submitted_at": prior.submitted_at,
            "note": prior.note,
        })
    entries.append({
        "seq": len(entries) + 1,
        "kind": "final_thesis_submission",
        "version": version_text(record.version),
        "manuscript_number": record.manuscript_number,
        "submitted_at": record.submitted_at,
        "note": record.receipt_note,
    })
    chain: list[dict[str, Any]] = []
    previous = "0" * 64
    for entry in entries:
        payload = dict(entry)
        payload["prev_hash"] = previous
        digest = sha256_obj(payload)
        row = dict(entry)
        row["prev_hash"] = previous
        row["record_sha256"] = digest
        chain.append(row)
        previous = digest
    return chain


def verify_submission_ledger(chain: Sequence[Mapping[str, Any]]
                             ) -> dict[str, Any]:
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
        "detail": (f"链长 {len(chain)} 条，链头摘要 {previous[:16]}…，"
                   f"不一致条目 {len(mismatched)} 条"),
    }


def check_file_manifest(files: Sequence[FileEntry]) -> list[ManifestCheck]:
    """逐份文件独立复算 SHA-256 与字节数，并与登记值比对。"""
    checks: list[ManifestCheck] = []
    for entry in files:
        row = ManifestCheck(
            name=entry.name,
            role=entry.role,
            declared_sha256=entry.sha256,
            declared_size=entry.size_bytes,
            required_role=entry.role in REQUIRED_MANIFEST_ROLES,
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
            row.issues.append(f"复算字节数与登记值不一致：登记 "
                              f"{entry.size_bytes}，复算 {row.recomputed_size}")
        checks.append(row)
    return checks


def check_manifest_against_thesis(files: Sequence[FileEntry],
                                  sections: Sequence[ThesisSection],
                                  revisions: Sequence[RevisionRecord]
                                  ) -> dict[str, Any]:
    """用清单里的终稿正文反过来印证修订锚点确实落在提交稿中。

    清单中 ``final_thesis_body`` 角色的正文若不含某条修订的锚点，说明
    「登记的终稿正文」与「登记的修订位置」互相矛盾，如实记为不一致。
    """
    body_entry = next((entry for entry in files
                       if entry.role == "final_thesis_body"), None)
    if body_entry is None:
        return {
            "verifiable": False,
            "body_file_present": False,
            "missing_anchor_ids": [],
            "consistent": False,
            "detail": "清单中缺少 final_thesis_body 角色的终稿正文",
        }
    body = compact_text(body_entry.content)
    missing: list[str] = []
    for revision in revisions:
        anchor = compact_text(revision.anchor)
        if anchor and anchor not in body:
            missing.append(revision.revision_id)
    return {
        "verifiable": True,
        "body_file_present": True,
        "body_file_name": body_entry.name,
        "missing_anchor_ids": missing,
        "consistent": not missing,
        "detail": (f"已用清单中终稿正文复算 {len(revisions)} 条修订锚点，"
                   f"未命中 {len(missing)} 条"),
    }


def check_upstream_chapter_coverage(
        upstream: Mapping[str, Any],
        sections: Sequence[ThesisSection]) -> dict[str, Any]:
    """核对终稿章节是否覆盖 097 整合稿的章节（按序号优先、标题近似兜底）。

    上游不可用时如实记为不可核对，不据此判定终稿缺章。
    """
    if not bool(_as_mapping(upstream).get("available")):
        return {
            "verifiable": False,
            "upstream_chapter_total": 0,
            "matched_total": 0,
            "missing_titles": [],
            "consistent": False,
            "detail": "上游 097 产物不可用，未做章节覆盖对照",
        }
    data = _as_mapping(upstream)
    upstream_chapters = _as_sequence(data.get("chapters"))
    upstream_numbers = [_as_text(_as_mapping(item).get("number")).strip()
                        for item in upstream_chapters]
    upstream_titles = [normalize_space(_as_mapping(item).get("title"))
                       for item in upstream_chapters]
    matched = 0
    missing_titles: list[str] = []
    for number, title in zip(upstream_numbers, upstream_titles):
        hit = False
        for section in sections:
            if number and section.number == number:
                hit = True
                break
        if not hit and title:
            for section in sections:
                if jaro_winkler(normalize_title(title),
                                section.normalized_title()) >= TITLE_MATCH_THRESHOLD:
                    hit = True
                    break
        if hit:
            matched += 1
        else:
            missing_titles.append(title or number)
    return {
        "verifiable": True,
        "upstream_chapter_total": len(upstream_chapters),
        "matched_total": matched,
        "missing_titles": missing_titles,
        "consistent": not missing_titles and bool(upstream_chapters),
        "detail": (f"上游 097 整合稿 {len(upstream_chapters)} 章，"
                   f"终稿覆盖 {matched} 章，缺章 {len(missing_titles)} 章"),
    }


# ---------------------------------------------------------------------------
# 10. 纯标准库 PDF 1.4 写入器
# ---------------------------------------------------------------------------


def ascii_transliterate(value: Any) -> str:
    """把非 ASCII 字符确定性转写为 ``[U+XXXX]`` / ``[U+XXXXXXXX]``。

    Helvetica/WinAnsi 无法呈现 CJK，因此 PDF 内容流只承载 ASCII。该转写
    是一一对应、可逆的（见 ``ascii_restore``），不是省略、截断或占位；
    完整中文全文另见同名 ``.md``。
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


def _token_width(token: str) -> int:
    """按 ASCII 化后的显示宽度估算一个片段的列数。

    ``[U+XXXX]`` 标记按其实际字符数计宽，保证不会被从中间切断。
    """
    width = 0
    index = 0
    while index < len(token):
        match = ASCII_MARKER_RE.match(token, index)
        if match:
            width += len(match.group(0))
            index = match.end()
            continue
        width += 1
        index += 1
    return width


def _split_oversized(token: str, width: int) -> list[str]:
    """把超长片段按宽度硬切，但不切开 ``[U+XXXX]`` 标记。"""
    pieces: list[str] = []
    current = ""
    index = 0
    while index < len(token):
        match = ASCII_MARKER_RE.match(token, index)
        atom = match.group(0) if match else token[index]
        if current and _token_width(current) + _token_width(atom) > width:
            pieces.append(current)
            current = ""
        current += atom
        index += len(atom)
    if current:
        pieces.append(current)
    return pieces or [""]


def split_pdf_line(text: Any, width: int) -> list[str]:
    """把一行文本折成若干 ASCII 行，切分点不落在 ``[U+XXXX]`` 标记中间。"""
    if width < 12:
        raise PDFBuildError(f"折行宽度过小：{width}")
    source = ascii_transliterate(text)
    if not source:
        return [""]
    tokens: list[str] = []
    buffer = ""
    for piece in re.split(r"(\s+)", source):
        if not piece:
            continue
        if not piece.strip():
            if buffer:
                tokens.append(buffer)
                buffer = ""
            continue
        buffer += piece
    if buffer:
        tokens.append(buffer)

    lines: list[str] = []
    current = ""
    for token in tokens:
        token_width = _token_width(token)
        if token_width > width:
            if current:
                lines.append(current)
                current = ""
            lines.extend(_split_oversized(token, width))
            continue
        if not current:
            current = token
        elif _token_width(current) + 1 + token_width <= width:
            current = current + " " + token
        else:
            lines.append(current)
            current = token
    if current:
        lines.append(current)
    return lines


def wrap_for_pdf(value: Any, width: int = PDF_LINE_WIDTH) -> list[str]:
    """按 PDF 安全字符宽度把一行折成多行。"""
    return split_pdf_line(value, width)


def pdf_line_style(line: str) -> tuple[str, int, str]:
    """按行首标记决定字体与字号；返回 (字体名, 字号, 正文)。"""
    if line.startswith(PDF_TITLE_MARKER):
        return "F2", PDF_TITLE_FONT_SIZE, line[len(PDF_TITLE_MARKER):]
    if line.startswith(PDF_SECTION_MARKER):
        return "F2", PDF_SECTION_FONT_SIZE, line[len(PDF_SECTION_MARKER):]
    return "F1", PDF_FONT_SIZE, line


def pdf_line_needle(line: str) -> str:
    """逻辑行在 PDF 内容流中的可见形式（去掉行首样式标记与全部空白）。

    用于把「同名 .md 的逻辑行」与「PDF 内容流的实际字符」逐行对照。
    """
    _, _, text = pdf_line_style(line)
    return re.sub(r"\s+", "", ascii_transliterate(text))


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
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("D:%Y%m%d%H%M%SZ")


def build_thesis_pdf(lines: Sequence[str], *,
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
        raise PDFBuildError("论文终稿逻辑行为空，拒绝生成空壳 PDF")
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
        f"/Creator (Step100-FinalDefense) "
        f"/CreationDate ({pdf_date_string(creation_date)}) >>"
    ).encode("ascii")
    return assemble_pdf(bodies, total_objects, root_id=catalog_id,
                        info_id=info_id, page_count=page_count,
                        title=title, author=author)


def parse_xref(payload: bytes) -> tuple[int, dict[int, int]]:
    """解析 startxref 与 xref 表，返回 (xref 偏移, {对象号: 偏移})。

    解析失败（startxref 不指向 ``xref``、表项格式损坏）时返回 (偏移, {})，
    由调用方判为不合法，而不是「看作通过」。
    """
    offsets: dict[int, int] = {}
    match = STARTXREF_RE.search(payload)
    if not match:
        return -1, offsets
    start = int(match.group(1))
    if start < 0 or start >= len(payload) or payload[start:start + 4] != b"xref":
        return start, offsets
    lines = payload[start:].split(b"\n")
    if len(lines) < 3 or lines[0].strip() != b"xref":
        return start, offsets
    head = lines[1].split()
    if len(head) != 2:
        return start, offsets
    try:
        first, count = int(head[0]), int(head[1])
    except ValueError:
        return start, offsets
    for index in range(count):
        position = 2 + index
        if position >= len(lines):
            break
        parts = lines[position].split()
        if len(parts) < 3 or parts[2] != b"n":
            continue
        try:
            offset = int(parts[0])
        except ValueError:
            continue
        offsets[first + index] = offset
    return start, offsets


def scan_object_offsets(payload: bytes) -> dict[int, int]:
    """独立扫描 PDF 字节中每个 ``N 0 obj`` 的真实起始偏移。"""
    found: dict[int, int] = {}
    for match in OBJECT_SCAN_RE.finditer(payload):
        found[int(match.group(1))] = match.start()
    return found


def validate_pdf_bytes(payload: bytes) -> dict[str, Any]:
    """字节级校验 PDF 合法性：头、xref、trailer、startxref、偏移、长度、页数。

    断言是可失败的：偏移写错则 ``object_offsets_valid`` 为 False；startxref
    指错位置则 ``startxref_offset_valid`` 为 False；xref 表与独立扫描出的
    真实对象位置不一致则 ``offsets_match_scan`` 为 False。自测中含负例。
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
    match = STARTXREF_RE.search(payload)
    if match:
        startxref_value = int(match.group(1))
        startxref_ok = (0 <= startxref_value < len(payload)
                        and payload[startxref_value:startxref_value + 4]
                        == b"xref")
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

    table_offsets = parse_xref(payload)[1]
    scanned_offsets = scan_object_offsets(payload)
    checks["offsets_match_scan"] = bool(table_offsets) and table_offsets == scanned_offsets
    checks["scanned_object_total"] = len(scanned_offsets)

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

    endobj_count = payload.count(b"\nendobj\n")
    checks["endobj_count"] = endobj_count
    checks["endobj_count_matches"] = endobj_count == object_count

    bool_keys = [key for key, value in checks.items() if isinstance(value, bool)]
    checks["all_ok"] = all(bool(checks[key]) for key in bool_keys)
    return checks


def pdf_object_offsets(payload: bytes) -> dict[int, int]:
    """从 PDF 字节解析 xref 表，返回 ``{对象号: 字节偏移}``。"""
    _, offsets = parse_xref(payload)
    return offsets


def extract_pdf_text(payload: bytes) -> list[str]:
    """从内容流的 ``(...) Tj`` 里按顺序取回文本行（用于内容级断言）。"""
    lines: list[str] = []
    for match in TJ_PATTERN.finditer(payload):
        raw = match.group(0)
        body = raw[1:raw.rfind(b")")]
        lines.append(body.decode("ascii", "replace")
                     .replace("\\(", "(").replace("\\)", ")")
                     .replace("\\\\", "\\"))
    return lines


def pdf_layout_record(document: PDFDocument,
                      validation: Mapping[str, Any]) -> dict[str, Any]:
    """生成可复核的 PDF 布局记录（不含大段正文）。"""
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
        "payload_sha256": hashlib.sha256(document.payload).hexdigest(),
        "validation": dict(validation),
        "statement": (
            "PDF 由纯标准库装配：Catalog/Pages/Page/Contents/Font(Helvetica) "
            "对象齐备，xref 偏移按写入前字节长度精确计算，可由 "
            "validate_pdf_bytes 独立复算；非 ASCII 正文以可逆 [U+XXXX] "
            "转写进内容流，完整中文全文见同名 .md。"),
    }


# ---------------------------------------------------------------------------
# 11. 产物渲染：终稿逻辑行、中文全文、结构化 JSON 与明细表
# ---------------------------------------------------------------------------


def table_lines(headers: Sequence[str],
                rows: Sequence[Sequence[Any]]) -> list[str]:
    """把表格渲染为 Markdown 表格行（供 PDF 逻辑行与 .md 复用）。"""
    return io.markdown_table(headers, rows).splitlines()


def _paragraph_lines(text: str) -> list[str]:
    """把正文按空行切成段落行。"""
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n", _as_text(text))]
    return [chunk for chunk in chunks if chunk]


def _appendix_lines(lines: list[str], title: str) -> list[str]:
    """追加一个小节标题。"""
    lines.append("")
    lines.append(f"## {title}")
    lines.append("")
    return lines


def defense_record_rows(bundle: FinalDefenseBundle) -> list[dict[str, Any]]:
    """答辩记录表（逐条提问登记）。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.ledger:
        rows.append({
            "question_id": row.question_id,
            "judge_id": row.judge_id,
            "judge_name": row.judge_name,
            "question_text": row.question_text,
            "opinion_type": row.opinion_type,
            "opinion_type_label": OPINION_TYPE_LABELS.get(
                row.opinion_type, OPINION_TYPE_LABELS["other"]),
            "related_chapters": "|".join(row.related_chapters),
            "requirement": row.requirement,
            "answer": row.answer,
            "decision": row.decision,
            "not_revise_reason": row.not_revise_reason,
            "revision_ids": "|".join(row.revision_ids),
            "closure_state": row.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                row.closure_state, row.closure_state),
            "detail": row.detail,
        })
    return rows


def revision_closure_rows(bundle: FinalDefenseBundle) -> list[dict[str, Any]]:
    """修订闭环表（每条修订要求在终稿中的定位结论）。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.revision_rows:
        rows.append({
            "revision_id": row.revision_id,
            "question_id": row.question_id,
            "requirement": row.requirement,
            "section_id": row.section_id,
            "anchor": row.anchor,
            "change_summary": row.change_summary,
            "locate_status": row.locate_status,
            "locate_label": LOCATE_LABELS.get(
                row.locate_status, row.locate_status),
            "located_section_id": row.located_section_id,
            "question_known": row.question_known,
            "section_known": row.section_known,
            "closure_state": row.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                row.closure_state, row.closure_state),
            "detail": row.detail,
        })
    return rows


def leftover_closure_rows(bundle: FinalDefenseBundle) -> list[dict[str, Any]]:
    """遗留项处置表（099 未闭环义务在终稿中的承接情况）。"""
    rows: list[dict[str, Any]] = []
    for row in bundle.leftover_rows:
        rows.append({
            "leftover_id": row.leftover_id,
            "source_question_id": row.source_question_id,
            "summary": row.summary,
            "disposition": row.disposition,
            "disposition_label": DISPOSITION_LABELS.get(
                row.disposition, "未登记处置"),
            "section_id": row.section_id,
            "anchor": row.anchor,
            "note": row.note,
            "locate_status": row.locate_status,
            "locate_label": LOCATE_LABELS.get(
                row.locate_status, row.locate_status),
            "located_section_id": row.located_section_id,
            "closure_state": row.closure_state,
            "closure_label": CLOSURE_LABELS.get(
                row.closure_state, row.closure_state),
            "detail": row.detail,
        })
    return rows


def thesis_logical_lines(bundle: FinalDefenseBundle) -> list[str]:
    """终稿的完整逻辑行（PDF 内容流与同名 .md 的唯一内容来源）。"""
    thesis = bundle.thesis
    lines: list[str] = []
    lines.append(f"# {thesis.title}")
    lines.append("")
    lines.append("## 终稿信息")
    lines.append("")
    lines.append(f"- 题目：{thesis.title}")
    lines.append(f"- 作者：{thesis.candidate or '（未登记）'}")
    lines.append(f"- 终稿版本：{thesis.version_raw or version_text(thesis.version)}"
                 f"（规范化为 {version_text(thesis.version)}）")
    lines.append(f"- 终稿定稿时间：{thesis.finalized_at or '（未登记）'}")
    lines.append(f"- 正式答辩时间：{bundle.defended_at or '（未登记）'}")
    lines.append(f"- 答辩地点：{bundle.venue or '（未登记）'}")
    lines.append(f"- 生成时间（UTC）：{bundle.generated_at}")
    lines.append(f"- 产物来源：{bundle.data_origin}")
    lines.append("")

    _appendix_lines(lines, "声明与边界")
    lines.append(f"- {SCOPE_STATEMENT}")
    lines.append(f"- {OFFLINE_STATEMENT}")
    lines.append(f"- {NO_JUDGE_STATEMENT}")
    lines.append(f"- {ARCHIVE_STATEMENT}")
    lines.append(f"- {PENDING_STATEMENT}")
    lines.append(f"- {SYNTHETIC_STATEMENT}")
    lines.append(f"- 机器标记：{QUESTION_TAG}")
    lines.append(f"- 机器标记：{REVISION_TAG}")
    lines.append(f"- 机器标记：{LEFTOVER_TAG}")
    lines.append(f"- 机器标记：{ARCHIVE_TAG}")
    lines.append(f"- 机器标记：{OFFLINE_TAG}")
    lines.append(f"- 机器标记：{NO_JUDGE_TAG}")
    lines.append("")

    _appendix_lines(lines, "核心问题回指")
    lines.extend(table_lines(
        ["核心问题编号", "问题陈述", "承接章节", "终稿章节标题"],
        [[_as_text(item.get("question_id")),
          _as_text(item.get("statement")),
          "|".join(_as_text_list(item.get("chapters"))),
          "、".join(section.title for section in thesis.sections
                    if section.section_id in _as_text_list(
                        item.get("chapters")))]
         for item in thesis.core_question_refs]))
    lines.append("")

    _appendix_lines(lines, "终稿正文")
    for section in thesis.sections:
        lines.append(f"## 第 {section.number} 章 {section.title}")
        lines.append("")
        for paragraph in _paragraph_lines(section.body):
            lines.append(paragraph)
            lines.append("")
    lines.append("")

    _appendix_lines(lines, "附录 A 答辩记录（评委问题逐条登记）")
    lines.append("")
    lines.append(f"答辩委员会："
                 + "、".join(f"{member.name}（{member.role or '委员'}）"
                             for member in bundle.panel))
    lines.append(f"会议纪要登记提问总数：{bundle.minutes_total}；"
                 f"本步记录条数：{bundle.coverage.get('recorded_total', 0)}；"
                 f"已闭环：{bundle.coverage.get('closed_total', 0)}；"
                 f"差集：{bundle.coverage.get('difference_total', 0)}")
    lines.append("")
    lines.extend(table_lines(
        ["提问编号", "评委", "意见类型", "提问内容", "涉及章节", "修订要求",
         "答复", "评委决定", "不修订理由", "对应修订", "闭环状态", "依据"],
        [[row.question_id, row.judge_name or row.judge_id,
          OPINION_TYPE_LABELS.get(row.opinion_type,
                                  OPINION_TYPE_LABELS["other"]),
          row.question_text, "|".join(row.related_chapters),
          row.requirement or "（无）", row.answer or "（未登记）",
          row.decision or "（未登记）", row.not_revise_reason or "（无）",
          "|".join(row.revision_ids) or "（无）",
          CLOSURE_LABELS.get(row.closure_state, row.closure_state),
          row.detail]
         for row in bundle.ledger]))
    lines.append("")

    _appendix_lines(lines, "附录 B 修订项闭环表")
    lines.append("")
    lines.extend(table_lines(
        ["修订编号", "对应提问", "修订要求", "声明章节", "锚点", "定位结果",
         "命中章节", "闭环状态", "依据"],
        [[row.revision_id, row.question_id, row.requirement,
          row.section_id or "（未声明）", row.anchor,
          LOCATE_LABELS.get(row.locate_status, row.locate_status),
          row.located_section_id or "（无）",
          CLOSURE_LABELS.get(row.closure_state, row.closure_state),
          row.detail]
         for row in bundle.revision_rows]))
    lines.append("")

    _appendix_lines(lines, "附录 C 模拟答辩遗留项处置表")
    lines.append("")
    lines.append(bundle.upstream_leftover_check.get("detail", "（无对照信息）"))
    lines.append("")
    lines.extend(table_lines(
        ["遗留项编号", "来源提问", "遗留内容", "处置方式", "承接章节", "锚点",
         "定位结果", "闭环状态", "说明"],
        [[row.leftover_id, row.source_question_id, row.summary,
          DISPOSITION_LABELS.get(row.disposition, "未登记处置"),
          row.section_id or "（未声明）", row.anchor or "（未给出）",
          LOCATE_LABELS.get(row.locate_status, row.locate_status),
          CLOSURE_LABELS.get(row.closure_state, row.closure_state),
          row.detail]
         for row in bundle.leftover_rows]))
    lines.append("")

    _appendix_lines(lines, "附录 D 论文终稿提交回执与归档")
    lines.append("")
    submission = bundle.submission
    lines.append(f"- 提交系统：{submission.system or '（未登记）'}")
    lines.append(f"- 系统受理号：{submission.system_ref or '（未登记）'}")
    lines.append(f"- 稿件编号：{submission.manuscript_number or '（未登记）'}")
    lines.append(f"- 提交版本：{version_text(submission.version) or '（未登记）'}")
    lines.append(f"- 提交时间：{submission.submitted_at or '（未登记）'}")
    lines.append(f"- 提交人：{submission.operator or '（未登记）'}")
    lines.append(f"- 回执备注：{submission.receipt_note or '（无）'}")
    lines.append(f"- 归档状态：{bundle.archive.status}")
    lines.append(f"- 人工确认状态：{bundle.human_gate_state}"
                 + (f"（{bundle.human_confirmed_by}，"
                    f"{bundle.human_confirmed_at}）"
                    if bundle.human_confirmed_by else ""))
    lines.append("")
    lines.append("提交归档哈希链（逐条可复算）：")
    lines.append("")
    lines.extend(table_lines(
        ["序号", "记录类型", "版本", "稿件编号", "提交时间", "前序摘要",
         "本条摘要"],
        [[_as_text(row.get("seq")), _as_text(row.get("kind")),
          _as_text(row.get("version")),
          _as_text(row.get("manuscript_number")),
          _as_text(row.get("submitted_at")),
          _as_text(row.get("prev_hash"))[:16],
          _as_text(row.get("record_sha256"))[:16]]
         for row in bundle.submission_chain]))
    lines.append("")
    lines.append(f"链头摘要：{bundle.chain_verification.get('head_sha256', '')}")
    lines.append(f"链复算结论：{bundle.chain_verification.get('detail', '')}")
    lines.append("")

    _appendix_lines(lines, "附录 E 随稿文件清单（SHA-256 独立复算）")
    lines.append("")
    lines.extend(table_lines(
        ["文件名", "角色", "登记 SHA-256", "复算 SHA-256", "摘要一致",
         "登记字节数", "复算字节数", "字节一致", "问题"],
        [[row.name, row.role, row.declared_sha256[:16],
          row.recomputed_sha256[:16], "是" if row.sha256_match else "否",
          row.declared_size, row.recomputed_size,
          "是" if row.size_match else "否", "；".join(row.issues) or "无"]
         for row in bundle.manifest_checks]))
    lines.append("")
    lines.append(f"清单内容与终稿正文互相印证："
                 f"{bundle.manifest_cross.get('detail', '（无）')}")
    lines.append("")

    _appendix_lines(lines, "附录 F 上游对照")
    lines.append("")
    lines.append(f"- 上游 099（模拟答辩）："
                 f"{bundle.upstream_simulation.get('detail', '（无）')}")
    lines.append(f"- 上游 097（论文整合稿）："
                 f"{bundle.upstream_draft.get('detail', '（无）')}")
    lines.append(f"- 终稿章节覆盖上游整合稿："
                 f"{bundle.upstream_chapter_coverage.get('detail', '（无）')}")
    lines.append("")
    lines.append(f"总体状态：{bundle.overall_state}")
    if bundle.issues:
        lines.append("")
        lines.append("待处理问题：")
        lines.append("")
        for issue in bundle.issues:
            lines.append(f"- {issue}")
    lines.append("")
    return lines


def render_thesis_markdown(bundle: FinalDefenseBundle) -> str:
    """同名中文全文（与 PDF 内容一一对应）。"""
    lines = thesis_logical_lines(bundle)
    header = [
        f"# {bundle.thesis.title}（终稿全文）",
        "",
        "> 本文件是 `outputs/100_final_thesis.pdf` 的完整中文全文；"
        "PDF 内容流以可逆的 [U+XXXX] 转写承载 ASCII，两者内容逐行对应。",
        "",
    ]
    return "\n".join(header + lines) + "\n"


def render_receipt_markdown(bundle: FinalDefenseBundle) -> str:
    """答辩记录与终稿提交回执全文。"""
    lines: list[str] = []
    lines.append(f"# 答辩记录与学位论文终稿提交回执")
    lines.append("")
    lines.append(f"- 论文题目：{bundle.thesis.title}")
    lines.append(f"- 终稿版本：{bundle.thesis.version_raw or version_text(bundle.thesis.version)}"
                 f"（规范化为 {version_text(bundle.thesis.version)}）")
    lines.append(f"- 答辩时间：{bundle.defended_at}")
    lines.append(f"- 生成时间（UTC）：{bundle.generated_at}")
    lines.append(f"- 数据来源：{bundle.data_origin}")
    lines.append("")
    lines.append(f"## 边界声明")
    lines.append("")
    lines.append(f"- {SCOPE_STATEMENT}")
    lines.append(f"- {OFFLINE_STATEMENT}")
    lines.append(f"- {NO_JUDGE_STATEMENT}")
    lines.append(f"- {PENDING_STATEMENT}")
    lines.append("")
    lines.append("## 一、答辩记录（评委问题逐条登记）")
    lines.append("")
    lines.extend(table_lines(
        ["提问编号", "评委", "意见类型", "提问内容", "涉及章节", "修订要求",
         "答复", "评委决定", "不修订理由", "对应修订", "闭环状态"],
        [[row.question_id, row.judge_name or row.judge_id,
          OPINION_TYPE_LABELS.get(row.opinion_type,
                                  OPINION_TYPE_LABELS["other"]),
          row.question_text, "|".join(row.related_chapters),
          row.requirement or "（无）", row.answer or "（未登记）",
          row.decision or "（未登记）", row.not_revise_reason or "（无）",
          "|".join(row.revision_ids) or "（无）",
          CLOSURE_LABELS.get(row.closure_state, row.closure_state)]
         for row in bundle.ledger]))
    lines.append("")
    lines.append(f"提问条数差集核对：{bundle.coverage.get('detail', '')}")
    lines.append("")
    lines.append("## 二、修订项闭环")
    lines.append("")
    lines.extend(table_lines(
        ["修订编号", "对应提问", "修订要求", "锚点", "定位结果", "命中章节",
         "闭环状态"],
        [[row.revision_id, row.question_id, row.requirement, row.anchor,
          LOCATE_LABELS.get(row.locate_status, row.locate_status),
          row.located_section_id or "（无）",
          CLOSURE_LABELS.get(row.closure_state, row.closure_state)]
         for row in bundle.revision_rows]))
    lines.append("")
    lines.append("## 三、模拟答辩遗留项处置")
    lines.append("")
    lines.extend(table_lines(
        ["遗留项编号", "来源提问", "遗留内容", "处置方式", "承接章节", "锚点",
         "闭环状态"],
        [[row.leftover_id, row.source_question_id, row.summary,
          DISPOSITION_LABELS.get(row.disposition, "未登记处置"),
          row.section_id or "（未声明）", row.anchor or "（未给出）",
          CLOSURE_LABELS.get(row.closure_state, row.closure_state)]
         for row in bundle.leftover_rows]))
    lines.append("")
    lines.append("## 四、终稿提交回执与归档")
    lines.append("")
    submission = bundle.submission
    lines.extend(table_lines(
        ["字段", "值"],
        [["提交系统", submission.system or "（未登记）"],
         ["系统受理号", submission.system_ref or "（未登记）"],
         ["稿件编号", submission.manuscript_number or "（未登记）"],
         ["提交版本", version_text(submission.version) or "（未登记）"],
         ["提交时间", submission.submitted_at or "（未登记）"],
         ["提交人", submission.operator or "（未登记）"],
         ["回执备注", submission.receipt_note or "（无）"],
         ["归档状态", bundle.archive.status],
         ["人工确认状态", bundle.human_gate_state],
         ["链头摘要", bundle.chain_verification.get("head_sha256", "")]]))
    lines.append("")
    lines.append("## 五、随稿文件清单")
    lines.append("")
    lines.extend(table_lines(
        ["文件名", "角色", "登记 SHA-256", "复算 SHA-256", "摘要一致",
         "字节一致"],
        [[row.name, row.role, row.declared_sha256, row.recomputed_sha256,
          "是" if row.sha256_match else "否",
          "是" if row.size_match else "否"]
         for row in bundle.manifest_checks]))
    lines.append("")
    lines.append(f"总体状态：{bundle.overall_state}")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_final_defense_json(bundle: FinalDefenseBundle,
                              pdf_validation: Mapping[str, Any],
                              artifacts: Sequence[Mapping[str, Any]]
                              ) -> dict[str, Any]:
    """结构化总报告。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": bundle.mode,
        "data_origin": bundle.data_origin,
        "synthetic": bundle.synthetic,
        "notice": bundle.notice,
        "generated_at": bundle.generated_at,
        "spec": {
            "duty": spec_of(STEP_NUM).duty,
            "inputs": spec_of(STEP_NUM).inputs,
            "outputs": spec_of(STEP_NUM).outputs,
            "acceptance": spec_of(STEP_NUM).acceptance,
            "artifact": spec_of(STEP_NUM).artifact,
            "rk": spec_of(STEP_NUM).rk,
        },
        "thesis": bundle.thesis.to_dict(),
        "defense": {
            "defended_at": bundle.defended_at,
            "venue": bundle.venue,
            "minutes_total": bundle.minutes_total,
            "panel": [member.to_dict() for member in bundle.panel],
            "question_total": len(bundle.questions),
        },
        "question_ledger": [row.to_dict() for row in bundle.ledger],
        "coverage": dict(bundle.coverage),
        "revision_closure": [row.to_dict() for row in bundle.revision_rows],
        "leftover_closure": [row.to_dict() for row in bundle.leftover_rows],
        "submission": bundle.submission.to_dict(),
        "prior_submissions": [prior.to_dict() for prior in bundle.priors],
        "archive": bundle.archive.to_dict(),
        "submission_chain": [dict(row) for row in bundle.submission_chain],
        "chain_verification": dict(bundle.chain_verification),
        "manifest_checks": [row.to_dict() for row in bundle.manifest_checks],
        "manifest_cross": dict(bundle.manifest_cross),
        "upstream_simulation": dict(bundle.upstream_simulation),
        "upstream_draft": dict(bundle.upstream_draft),
        "upstream_leftover_check": dict(bundle.upstream_leftover_check),
        "upstream_chapter_coverage": dict(bundle.upstream_chapter_coverage),
        "metrics": dict(bundle.metrics),
        "issues": list(bundle.issues),
        "overall_state": bundle.overall_state,
        "human_gate_state": bundle.human_gate_state,
        "human_confirmed_by": bundle.human_confirmed_by,
        "human_confirmed_at": bundle.human_confirmed_at,
        "human_note": bundle.human_note,
        "pdf_validation": dict(pdf_validation),
        "artifacts": [dict(item) for item in artifacts],
        "scope_statement": SCOPE_STATEMENT,
        "disclaimers": [
            OFFLINE_STATEMENT, NO_JUDGE_STATEMENT, ARCHIVE_STATEMENT,
            PENDING_STATEMENT, SYNTHETIC_STATEMENT,
        ],
        "tags": {
            "question": QUESTION_TAG,
            "revision": REVISION_TAG,
            "leftover": LEFTOVER_TAG,
            "archive": ARCHIVE_TAG,
            "offline": OFFLINE_TAG,
            "no_judge": NO_JUDGE_TAG,
        },
    }


def render_submission_archive_json(bundle: FinalDefenseBundle,
                                   artifacts: Sequence[Mapping[str, Any]]
                                   ) -> dict[str, Any]:
    """提交归档 JSON：提交记录、哈希链、文件清单复算与实际产物摘要。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": bundle.generated_at,
        "mode": bundle.mode,
        "data_origin": bundle.data_origin,
        "defense": {
            "defended_at": bundle.defended_at,
            "venue": bundle.venue,
            "minutes_total": bundle.minutes_total,
        },
        "submission": bundle.submission.to_dict(),
        "prior_submissions": [prior.to_dict() for prior in bundle.priors],
        "archive_check": bundle.archive.to_dict(),
        "submission_chain": [dict(row) for row in bundle.submission_chain],
        "chain_verification": dict(bundle.chain_verification),
        "manifest_checks": [row.to_dict() for row in bundle.manifest_checks],
        "manifest_cross": dict(bundle.manifest_cross),
        "generated_artifacts": [dict(item) for item in artifacts],
        "overall_state": bundle.overall_state,
        "human_gate_state": bundle.human_gate_state,
        "statements": {
            "offline": OFFLINE_STATEMENT,
            "no_judge": NO_JUDGE_STATEMENT,
            "archive": ARCHIVE_STATEMENT,
            "pending": PENDING_STATEMENT,
        },
        "tags": {
            "archive": ARCHIVE_TAG,
            "offline": OFFLINE_TAG,
        },
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录。"""
    failed = [case.get("name") for case in cases if not case.get("passed")]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": len(cases) - len(failed),
        "failed": failed,
        "notice": SELFTEST_NOTICE,
        "cases": [dict(case) for case in cases],
    }


def render_verification_payload(bundle: FinalDefenseBundle,
                                artifacts: Sequence[Mapping[str, Any]],
                                pdf_validation: Mapping[str, Any],
                                recomputed: Mapping[str, Any]) -> dict[str, Any]:
    """核验记录。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": bundle.generated_at,
        "mode": bundle.mode,
        "data_origin": bundle.data_origin,
        "artifact_count": len(artifacts),
        "artifacts": [dict(item) for item in artifacts],
        "pdf_validation": dict(pdf_validation),
        "coverage": dict(bundle.coverage),
        "archive": bundle.archive.to_dict(),
        "chain_verification": dict(bundle.chain_verification),
        "manifest_checks": [row.to_dict() for row in bundle.manifest_checks],
        "recomputed_from_disk": dict(recomputed),
        "overall_state": bundle.overall_state,
        "human_gate_state": bundle.human_gate_state,
        "issues": list(bundle.issues),
    }


# ---------------------------------------------------------------------------
# 12. 上游读取与结果装配
# ---------------------------------------------------------------------------


def read_upstream_simulation(ctx: Any) -> dict[str, Any]:
    """读取上游 099 模拟答辩产物（可选）；缺失不算失败，如实记不可用。

    099 的主产物是 Markdown 答辩记录；同目录下的结构化 JSON 才登记了逐条
    未闭环义务，因此本步只在它确实存在时读取，并取出未闭环义务集合与义务
    编号集合，供遗留项消化做逐条对照。
    """
    spec = spec_of(UPSTREAM_SIMULATION)
    view = ctx.upstream(UPSTREAM_SIMULATION, optional=True)
    if view is None:
        return {
            "step": UPSTREAM_SIMULATION,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": False,
            "path": "",
            "sha256": "",
            "obligation_total": 0,
            "unclosed_obligation_keys": [],
            "obligation_question_ids": [],
            "overall_state": "",
            "detail": "",
            "reason": (f"上游 {UPSTREAM_SIMULATION:03d} 产物不存在"
                       "（按可选输入处理，不推断其内容）"),
        }
    path = _Path(view.path)
    digest = ""
    detail = ""
    try:
        payload = path.read_bytes()
        digest = io.sha256_bytes(payload)
        detail = f"主产物 {len(payload)} 字节"
    except OSError as exc:
        return {
            "step": UPSTREAM_SIMULATION,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": True,
            "path": _relative_to_root(path),
            "sha256": "",
            "obligation_total": 0,
            "unclosed_obligation_keys": [],
            "obligation_question_ids": [],
            "overall_state": "",
            "detail": "",
            "reason": f"上游 {UPSTREAM_SIMULATION:03d} 读取失败：{exc}",
        }
    structured = path.parent / "099_mock_defense.json"
    obligation_total = 0
    unclosed_keys: list[str] = []
    obligation_ids: list[str] = []
    overall_state = ""
    if structured.is_file():
        try:
            payload_json = io.read_json(structured)
            obligations = _as_sequence(_as_mapping(payload_json).get("obligations"))
            obligation_total = len(obligations)
            for item in obligations:
                data = _as_mapping(item)
                question_id = _as_text(data.get("question_id")).strip()
                if question_id and question_id not in obligation_ids:
                    obligation_ids.append(question_id)
                if not _as_bool(data.get("closed"), default=False):
                    key = question_id or _as_text(data.get("judge_question")).strip()
                    if key and key not in unclosed_keys:
                        unclosed_keys.append(key)
            unclosed_keys = _as_text_list(
                _as_mapping(payload_json).get("unclosed_obligation_keys")) \
                or unclosed_keys
            overall_state = _as_text(
                _as_mapping(payload_json).get("overall_state")).strip()
            detail += (f"；结构化报告登记义务 {obligation_total} 条，"
                       f"未闭环 {len(unclosed_keys)} 条")
        except (OSError, ValueError) as exc:
            detail += f"；结构化报告读取失败：{exc}"
    else:
        detail += "；未找到同目录的结构化 JSON，无法取未闭环义务集合"
    return {
        "step": UPSTREAM_SIMULATION,
        "label": spec.slug,
        "artifact": spec.artifact_rel,
        "available": True,
        "path": _relative_to_root(path),
        "sha256": digest,
        "obligation_total": obligation_total,
        "unclosed_obligation_keys": unclosed_keys,
        "obligation_question_ids": obligation_ids,
        "overall_state": overall_state,
        "detail": detail,
        "reason": "",
    }


def read_upstream_draft(ctx: Any) -> dict[str, Any]:
    """读取上游 097 论文整合稿（可选）；缺失不算失败，如实记不可用。

    097 的主产物是 PDF；同目录下的结构化 JSON 才登记了章节清单与整合
    状态，因此本步只在它确实存在时读取，用于终稿章节覆盖对照。
    """
    spec = spec_of(UPSTREAM_DRAFT)
    view = ctx.upstream(UPSTREAM_DRAFT, optional=True)
    if view is None:
        return {
            "step": UPSTREAM_DRAFT,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": False,
            "path": "",
            "sha256": "",
            "chapter_total": 0,
            "chapters": [],
            "overall_state": "",
            "detail": "",
            "reason": (f"上游 {UPSTREAM_DRAFT:03d} 产物不存在"
                       "（按可选输入处理，不推断其内容）"),
        }
    path = _Path(view.path)
    digest = ""
    detail = ""
    try:
        payload = path.read_bytes()
        digest = io.sha256_bytes(payload)
        detail = f"主产物 {len(payload)} 字节"
    except OSError as exc:
        return {
            "step": UPSTREAM_DRAFT,
            "label": spec.slug,
            "artifact": spec.artifact_rel,
            "available": True,
            "path": _relative_to_root(path),
            "sha256": "",
            "chapter_total": 0,
            "chapters": [],
            "overall_state": "",
            "detail": "",
            "reason": f"上游 {UPSTREAM_DRAFT:03d} 读取失败：{exc}",
        }
    structured = path.parent / "097_thesis_integration.json"
    chapters: list[dict[str, Any]] = []
    overall_state = ""
    if structured.is_file():
        try:
            payload_json = io.read_json(structured)
            data = _as_mapping(payload_json)
            for item in _as_sequence(data.get("chapters")):
                chapter = _as_mapping(item)
                chapters.append({
                    "chapter_id": _as_text(chapter.get("chapter_id")),
                    "number": _as_text(chapter.get("number")),
                    "title": normalize_space(chapter.get("title")),
                })
            overall_state = _as_text(data.get("overall_state")).strip()
            detail += f"；结构化报告登记章节 {len(chapters)} 章"
        except (OSError, ValueError) as exc:
            detail += f"；结构化报告读取失败：{exc}"
    else:
        detail += "；未找到同目录的结构化 JSON，无法取章节清单"
    return {
        "step": UPSTREAM_DRAFT,
        "label": spec.slug,
        "artifact": spec.artifact_rel,
        "available": True,
        "path": _relative_to_root(path),
        "sha256": digest,
        "chapter_total": len(chapters),
        "chapters": chapters,
        "overall_state": overall_state,
        "detail": detail,
        "reason": "",
    }


def build_final_defense_bundle(parsed: Mapping[str, Any], *,
                                upstream_simulation: Mapping[str, Any],
                                upstream_draft: Mapping[str, Any],
                                generated_at: str,
                                mode: str,
                                data_origin: str) -> FinalDefenseBundle:
    """把解析结果与上游证据装配成可复算的最终结果集合。"""
    thesis: ThesisDoc = parsed["thesis"]
    panel: list[CommitteeMember] = parsed["panel"]
    questions: list[CommitteeQuestion] = parsed["questions"]
    revisions: list[RevisionRecord] = parsed["revisions"]
    leftovers: list[MockLeftover] = parsed["leftovers"]
    submission: SubmissionRecord = parsed["submission"]
    priors: list[PriorSubmission] = parsed["priors"]
    files: list[FileEntry] = parsed["files"]

    issues: list[str] = []

    ledger, ledger_issues = build_question_ledger(questions, panel, revisions)
    issues.extend(ledger_issues)
    coverage = question_coverage(ledger, int(parsed["minutes_total"]))
    if not coverage["consistent"]:
        issues.append(f"提问条数与会议纪要口径不一致：{coverage['detail']}")

    revision_rows, revision_issues = build_revision_closure(
        revisions, thesis.sections, questions)
    issues.extend(revision_issues)

    leftover_rows, leftover_issues = build_leftover_closure(
        leftovers, thesis.sections)
    issues.extend(leftover_issues)
    upstream_leftover_check = cross_check_upstream_leftovers(
        upstream_simulation, leftovers)
    if bool(upstream_leftover_check.get("verifiable")):
        if _as_text_list(upstream_leftover_check.get("unregistered_ids")):
            issues.append("上游 099 的未闭环义务未在本步登记："
                          + ", ".join(_as_text_list(
                              upstream_leftover_check["unregistered_ids"])))
        if _as_text_list(upstream_leftover_check.get("untraceable_source_ids")):
            issues.append("本步登记的遗留项来源编号在上游义务清单中不存在："
                          + ", ".join(_as_text_list(
                              upstream_leftover_check["untraceable_source_ids"])))

    archive = check_submission_archive(
        submission, priors, str(parsed["defended_at"]), thesis.finalized_at)
    issues.extend(archive.issues)

    chain = build_submission_ledger(submission, priors)
    chain_verification = verify_submission_ledger(chain)

    manifest_checks = check_file_manifest(files)
    for row in manifest_checks:
        issues.extend(f"文件 {row.name}：{item}" for item in row.issues)
    manifest_cross = check_manifest_against_thesis(files, thesis.sections,
                                                   revisions)
    if not bool(manifest_cross.get("consistent")):
        issues.append("清单中的终稿正文与登记的修订锚点互相矛盾："
                      + _as_text(manifest_cross.get("detail")))

    upstream_chapter_coverage = check_upstream_chapter_coverage(
        upstream_draft, thesis.sections)
    if bool(upstream_chapter_coverage.get("verifiable")) \
            and not bool(upstream_chapter_coverage.get("consistent")):
        issues.append("终稿章节未覆盖上游 097 整合稿："
                      + _as_text(upstream_chapter_coverage.get("detail")))

    closed_questions = sum(1 for row in ledger
                           if row.closure_state in CLOSED_CLOSURE_STATES)
    closed_revisions = sum(1 for row in revision_rows
                           if row.closure_state in CLOSED_CLOSURE_STATES)
    closed_leftovers = sum(1 for row in leftover_rows
                           if row.closure_state in CLOSED_CLOSURE_STATES)
    manifest_ok = bool(manifest_checks) and all(
        row.sha256_match and row.size_match for row in manifest_checks)

    metrics = {
        "question_total": len(questions),
        "question_closed_total": closed_questions,
        "question_unclosed_total": len(questions) - closed_questions,
        "minutes_total": int(parsed["minutes_total"]),
        "question_difference_total": int(coverage["difference_total"]),
        "revision_total": len(revisions),
        "revision_closed_total": closed_revisions,
        "leftover_total": len(leftovers),
        "leftover_closed_total": closed_leftovers,
        "manifest_total": len(manifest_checks),
        "manifest_matched_total": sum(
            1 for row in manifest_checks if row.sha256_match and row.size_match),
        "submission_chain_length": len(chain),
        "upstream_simulation_available": bool(
            upstream_simulation.get("available")),
        "upstream_draft_available": bool(upstream_draft.get("available")),
        "thesis_section_total": len(thesis.sections),
        "issue_total": len(issues),
    }

    blockers = [
        not coverage["consistent"],
        closed_questions != len(questions),
        closed_revisions != len(revisions),
        closed_leftovers != len(leftovers),
        archive.status != STATUS_OK,
        not manifest_ok,
        not bool(chain_verification.get("consistent")),
        not bool(manifest_cross.get("consistent")),
    ]
    overall_state = STATE_NEEDS_REWORK if any(blockers) else STATE_ARCHIVED

    bundle = FinalDefenseBundle(
        thesis=thesis,
        panel=panel,
        questions=questions,
        revisions=revisions,
        leftovers=leftovers,
        submission=submission,
        priors=priors,
        files=files,
        ledger=ledger,
        revision_rows=revision_rows,
        leftover_rows=leftover_rows,
        coverage=coverage,
        archive=archive,
        manifest_checks=manifest_checks,
        submission_chain=chain,
        chain_verification=chain_verification,
        manifest_cross=manifest_cross,
        upstream_simulation=dict(upstream_simulation),
        upstream_draft=dict(upstream_draft),
        upstream_leftover_check=upstream_leftover_check,
        upstream_chapter_coverage=upstream_chapter_coverage,
        minutes_total=int(parsed["minutes_total"]),
        defended_at=str(parsed["defended_at"]),
        venue=str(parsed["venue"]),
        human_gate_state=str(parsed["human_gate_state"]),
        human_confirmed_by=str(parsed["human_confirmed_by"]),
        human_confirmed_at=str(parsed["human_confirmed_at"]),
        human_note=str(parsed["human_note"]),
        data_origin=data_origin,
        mode=mode,
        generated_at=generated_at,
        synthetic=bool(parsed["synthetic"]),
        notice=str(parsed["notice"]),
        issues=issues,
        metrics=metrics,
        overall_state=overall_state,
    )
    return bundle


def load_input(ctx: Any) -> dict[str, Any]:
    """读取正式答辩与终稿提交材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


# ---------------------------------------------------------------------------
# 13. 内嵌自测
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any) -> dict[str, Any]:
    """构造一条自测用例记录；比较失败时 actual/expected 原样保留。"""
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


def _manifest_entry(name: str, role: str, content: str) -> dict[str, Any]:
    """构造一条带真实摘要的文件清单条目（摘要由正文独立复算得到）。"""
    payload = content.encode("utf-8")
    return {
        "name": name,
        "role": role,
        "content": content,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }


def _selftest_material() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。

    全部内容均为刻意区分词面的合成文本，用���让「提问条数差集」「修订锚点
    定位」「遗留项承接」「版本单调」「时间顺序」「摘要复算」等判定有确定的
    期望值；任何一处都不得被当作研究证据。
    """
    chapters = [
        {
            "section_id": "C1",
            "number": "1",
            "title": "合成第一章 登记口径",
            "body": ("本章说明合成研究的登记口径与冻结协议。"
                     "登记口径已按冻结协议固化，可由同一登记表逐项复算。"),
            "addresses_question_ids": ["Q1"],
        },
        {
            "section_id": "C2",
            "number": "2",
            "title": "合成第二章 对照设置",
            "body": ("本章说明合成研究的对照设置与偏差控制。"
                     "受限因素已在第二章说明，替代证据一并登记。"),
            "addresses_question_ids": ["Q2"],
        },
        {
            "section_id": "C3",
            "number": "3",
            "title": "合成第三章 适用范围",
            "body": ("本章说明合成研究的适用范围与局限。"
                     "方向相反读数已逐条登记方向性读数及其处理方式。"),
            "addresses_question_ids": ["Q3"],
        },
    ]
    body_text = "\n\n".join(
        f"{item['number']} {item['title']}\n{item['body']}" for item in chapters)
    minutes_text = ("合成答辩会议纪要：会议时间 2026-11-16T14:00:00+08:00，"
                    "评委三人，共提问三问，均已逐条记录并给出处理意见。")
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "thesis": {
            "title": "合成终稿题目：可复算流程的登记与归档",
            "candidate": "合成作者 B",
            "version": "v2.0",
            "finalized_at": "2026-11-16T20:30:00+08:00",
            "chapters": chapters,
            "core_question_refs": [
                {"question_id": "Q1", "statement": "合成核心问题一：登记口径",
                 "chapters": ["C1"]},
                {"question_id": "Q2", "statement": "合成核心问题二：对照设置",
                 "chapters": ["C2"]},
                {"question_id": "Q3", "statement": "合成核心问题三：适用范围",
                 "chapters": ["C3"]},
            ],
        },
        "defense": {
            "defended_at": "2026-11-16T14:00:00+08:00",
            "venue": "合成答辩室",
            "minutes_total": 3,
            "panel": [
                {"judge_id": "J1", "name": "合成评委甲", "role": "主席"},
                {"judge_id": "J2", "name": "合成评委乙", "role": "委员"},
                {"judge_id": "J3", "name": "合成评委丙", "role": "委员"},
            ],
            "questions": [
                {
                    "question_id": "Q-01", "judge_id": "J1",
                    "text": "合成提问一：登记口径如何复算？",
                    "opinion_type": "methodology",
                    "related_chapters": ["C1"],
                    "requirement": "在第一章补充登记口径的可复算说明",
                    "answer": "合成答复一：登记口径已按冻结协议固化",
                    "decision": "revise",
                    "asked_at": "2026-11-16T14:10:00+08:00",
                },
                {
                    "question_id": "Q-02", "judge_id": "J2",
                    "text": "合成提问二：对照设置如何成立？",
                    "opinion_type": "data",
                    "related_chapters": ["C2"],
                    "requirement": "在第二章补充受限条件下的对照说明",
                    "answer": "合成答复二：受限因素已在第二章说明",
                    "decision": "revise",
                    "asked_at": "2026-11-16T14:25:00+08:00",
                },
                {
                    "question_id": "Q-03", "judge_id": "J1",
                    "text": "合成提问三：编号是否已经统一？",
                    "opinion_type": "writing",
                    "related_chapters": ["C3"],
                    "requirement": "",
                    "answer": "合成答复三：编号已在校样阶段统一",
                    "decision": "not_revise",
                    "not_revise_reason": "合成理由：该事项已在 096 校样阶段完成",
                    "asked_at": "2026-11-16T14:40:00+08:00",
                },
            ],
        },
        "revisions": [
            {
                "revision_id": "R-01", "question_id": "Q-01",
                "requirement": "在第一章补充登记口径的可复算说明",
                "section_id": "C1",
                "anchor": "登记口径已按冻结协议固化",
                "change_summary": "合成修改一：在第一章补入登记口径说明",
                "revised_at": "2026-11-16T16:00:00+08:00",
            },
            {
                "revision_id": "R-02", "question_id": "Q-02",
                "requirement": "在第二章补充受限条件下的对照说明",
                "section_id": "C2",
                "anchor": "受限因素已在第二章说明",
                "change_summary": "合成修改二：在第二章补入受限条件段落",
                "revised_at": "2026-11-16T16:20:00+08:00",
            },
        ],
        "mock_defense_leftovers": [
            {
                "leftover_id": "L-01", "source_question_id": "Q-01",
                "summary": "合成遗留一：登记口径的复算示例需补齐",
                "disposition": "absorbed", "section_id": "C1",
                "anchor": "登记口径已按冻结协议固化",
                "note": "合成处置一：并入第一章登记口径说明",
                "source": "099_mock_defense",
            },
            {
                "leftover_id": "L-02", "source_question_id": "Q-02",
                "summary": "合成遗留二：受限条件下的替代证据需补齐",
                "disposition": "transferred", "section_id": "C2",
                "anchor": "替代证据一并登记",
                "note": "合成处置二：转入第二章受限条件段落",
                "source": "099_mock_defense",
            },
        ],
        "submission": {
            "status": "submitted",
            "system": "合成学位系统",
            "system_ref": "SYNTH-SYS-0001",
            "manuscript_number": "SYNTH-THESIS-0001",
            "version": "v2.0",
            "submitted_at": "2026-11-16T21:00:00+08:00",
            "operator": "合成提交人",
            "receipt_note": "合成回执：系统返回受理号 SYNTH-SYS-0001",
        },
        "prior_submissions": [
            {
                "version": "v1.0",
                "submitted_at": "2026-06-15T10:00:00+08:00",
                "manuscript_number": "SYNTH-THESIS-0000",
                "note": "合成历史提交一：初稿",
            },
            {
                "version": "v1.1",
                "submitted_at": "2026-09-20T10:00:00+08:00",
                "manuscript_number": "SYNTH-THESIS-0000-R1",
                "note": "合成历史提交二：校样稿",
            },
        ],
        "file_manifest": [
            _manifest_entry("100_final_thesis_body.md", "final_thesis_body",
                            body_text),
            _manifest_entry("100_defense_minutes.md", "defense_minutes",
                            minutes_text),
        ],
        "human_confirmation": {
            "status": "confirmed",
            "confirmed_by": "合成指导教师",
            "confirmed_at": "2026-11-16T22:00:00+08:00",
            "note": "合成确认：答辩记录与终稿版本已由指导教师核对",
        },
    }


def _bundle_for_material(material: Mapping[str, Any]) -> FinalDefenseBundle:
    """用合成材料装配一个结果集合（上游一律记为不可用，隔离外部依赖）。"""
    parsed = parse_input(_deep_copy(dict(material)))
    return build_final_defense_bundle(
        parsed,
        upstream_simulation={"available": False, "obligation_total": 0,
                             "unclosed_obligation_keys": [],
                             "obligation_question_ids": [], "detail": ""},
        upstream_draft={"available": False, "chapter_total": 0,
                        "chapters": [], "detail": ""},
        generated_at="2026-11-16T22:30:00+00:00",
        mode="selftest",
        data_origin=DATA_ORIGIN_SELFTEST,
    )


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数据模型往返、输入解析的异常
    分支、提问条数差集、提问闭环状态机、修订锚点四级定位、遗留项处置
    分支、提交归档（版本回退、时间倒置、编号重复、字段缺失）、哈希链
    篡改检测、文件清单摘要复算、PDF 字节结构与 xref 偏移自校验（含负例）。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本与相似度内核（已知参考值） ----
    cases.append(_case("sha256_text_known", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_text_empty", sha256_text(""),
                       "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2})
                       == sha256_obj({"b": 2, "a": 1}), True))
    cases.append(_case("canonical_json_sorted",
                       canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'))
    cases.append(_case("levenshtein_known",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_known",
                       _round(normalized_similarity("abc", "abd")), 0.6667))
    cases.append(_case("jaro_similarity_identical",
                       _round(jaro_similarity("abc", "abc")), 1.0))
    cases.append(_case("jaro_similarity_disjoint",
                       _round(jaro_similarity("abc", "xyz")), 0.0))
    cases.append(_case("jaro_winkler_prefix_reward",
                       _round(jaro_winkler("alpha", "alphb"), 4)
                       > _round(jaro_similarity("alpha", "alphb"), 4), True))
    cases.append(_case("token_jaccard_known",
                       _round(token_jaccard("a b", "b c")), 0.3333))
    cases.append(_case("token_jaccard_empty",
                       token_jaccard("", ""), 0.0))
    cases.append(_case("token_set_latin", sorted(token_set("Alpha Beta")),
                       ["alpha", "beta"]))
    cases.append(_case("token_set_cjk_single_chars",
                       sorted(token_set("甲乙")), ["乙", "甲"]))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("compact_text_removes_spaces",
                       compact_text("Q-1 A"), "q1a"))
    cases.append(_case("normalize_title_strips_punctuation",
                       normalize_title("1.2 Method: control"),
                       "1 2 method control"))
    cases.append(_case("as_bool_true_text", _as_bool("yes"), True))
    cases.append(_case("as_bool_default", _as_bool("unknown", default=True),
                       True))
    cases.append(_case("as_int_from_text", _as_int(" 42 "), 42))
    cases.append(_case("as_int_bad_text", _as_int("4x2", default=-1), -1))
    cases.append(_case("as_text_list_from_string",
                       _as_text_list("a, b ,c"), ["a", "b", "c"]))
    cases.append(_case("as_text_list_dedup",
                       _as_text_list(["a", "a", "b"]), ["a", "b"]))
    cases.append(_case("ratio_zero_denominator", _ratio(1, 0), 0.0))
    cases.append(_case("round_thirds", _round(1 / 3, 4), 0.3333))
    parsed_ts = parse_timestamp("2026-11-16T10:30:00+08:00")
    cases.append(_case("timestamp_hour", parsed_ts.hour, 10))
    cases.append(_case("timestamp_has_timezone", parsed_ts.tzinfo is not None,
                       True))
    cases.append(_case("timestamp_utc_conversion",
                       to_utc(parsed_ts).hour, 2))
    cases.append(_case("timestamp_date_only",
                       parse_timestamp("2026-11-16").hour, 0))
    cases.append(_expect_raises("timestamp_invalid_raises", ValueError,
                                lambda: parse_timestamp("2026/11/16")))
    cases.append(_case("version_parses_trailing_zero",
                       version_text(parse_version("v2.0")), "2"))
    cases.append(_case("version_parses_patch", parse_version("2.0.1"),
                       (2, 0, 1)))
    cases.append(_case("version_parses_plain", parse_version("3"), (3,)))
    cases.append(_expect_raises("version_invalid_raises", ArchiveRecordError,
                                lambda: parse_version("beta")))
    cases.append(_expect_raises("version_empty_raises", ArchiveRecordError,
                                lambda: parse_version("  ")))

    # ---- B. 数据模型往返 ----
    material = _selftest_material()
    parsed = parse_input(material)
    section = parsed["thesis"].sections[0]
    cases.append(_case("section_roundtrip",
                       ThesisSection.from_dict(section.to_dict()).to_dict(),
                       section.to_dict()))
    cases.append(_case("thesis_version_roundtrip",
                       ThesisDoc.from_dict(parsed["thesis"].to_dict()).version,
                       parsed["thesis"].version))
    question = parsed["questions"][0]
    cases.append(_case("question_roundtrip",
                       CommitteeQuestion.from_dict(question.to_dict()).to_dict(),
                       question.to_dict()))
    revision = parsed["revisions"][0]
    cases.append(_case("revision_roundtrip",
                       RevisionRecord.from_dict(revision.to_dict()).to_dict(),
                       revision.to_dict()))
    leftover = parsed["leftovers"][0]
    cases.append(_case("leftover_roundtrip",
                       MockLeftover.from_dict(leftover.to_dict()).to_dict(),
                       leftover.to_dict()))
    submission = parsed["submission"]
    cases.append(_case("submission_roundtrip",
                       SubmissionRecord.from_dict(
                           submission.to_dict()).to_dict(),
                       submission.to_dict()))
    prior = parsed["priors"][0]
    cases.append(_case("prior_submission_roundtrip",
                       PriorSubmission.from_dict(prior.to_dict()).to_dict(),
                       prior.to_dict()))
    entry = parsed["files"][0]
    cases.append(_case("file_entry_roundtrip",
                       FileEntry.from_dict(entry.to_dict()).to_dict(),
                       entry.to_dict()))
    panel_member = parsed["panel"][0]
    cases.append(_case("panel_member_roundtrip",
                       CommitteeMember.from_dict(
                           panel_member.to_dict()).to_dict(),
                       panel_member.to_dict()))

    # ---- C. 输入解析的异常分支 ----
    cases.append(_expect_raises(
        "parse_input_rejects_non_mapping", FinalDefenseSchemaError,
        lambda: parse_input(["not", "a", "mapping"])))
    broken = _deep_copy(material)
    broken["defense"]["questions"].append(
        _deep_copy(broken["defense"]["questions"][0]))
    cases.append(_expect_raises(
        "parse_input_rejects_duplicate_question_id", CommitteeRecordError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["defense"]["questions"] = []
    cases.append(_expect_raises(
        "parse_input_rejects_empty_questions", CommitteeRecordError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    del broken["defense"]["minutes_total"]
    cases.append(_expect_raises(
        "parse_input_requires_minutes_total", CommitteeRecordError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["revisions"][0]["anchor"] = ""
    cases.append(_expect_raises(
        "parse_input_requires_revision_anchor", RevisionClosureError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["thesis"]["chapters"].append(
        _deep_copy(broken["thesis"]["chapters"][0]))
    cases.append(_expect_raises(
        "parse_input_rejects_duplicate_section", ThesisStructureError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["file_manifest"][0]["content"] = ""
    cases.append(_expect_raises(
        "parse_input_requires_manifest_content", ManifestConsistencyError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["file_manifest"] = [broken["file_manifest"][1]]
    cases.append(_expect_raises(
        "parse_input_requires_manifest_role", ManifestConsistencyError,
        lambda: parse_input(broken)))
    broken = _deep_copy(material)
    broken["submission"]["version"] = "beta"
    cases.append(_expect_raises(
        "parse_input_rejects_bad_version", ArchiveRecordError,
        lambda: parse_input(broken)))

    # ---- D. 提问逐条记录与差集 ----
    ledger_rows, ledger_issues = build_question_ledger(
        parsed["questions"], parsed["panel"], parsed["revisions"])
    cases.append(_case("ledger_row_count", len(ledger_rows),
                       len(parsed["questions"])))
    cases.append(_case("ledger_closed_total", sum(
        1 for row in ledger_rows
        if row.closure_state in CLOSED_CLOSURE_STATES),
        len(parsed["questions"])))
    cases.append(_case("ledger_no_issue", ledger_issues, []))
    cases.append(_case("ledger_revision_link",
                       ledger_rows[0].revision_ids, ["R-01"]))
    coverage = question_coverage(ledger_rows, parsed["minutes_total"])
    cases.append(_case("coverage_difference_zero",
                       coverage["difference_total"], 0))
    cases.append(_case("coverage_consistent", coverage["consistent"], True))
    short = question_coverage(ledger_rows, len(ledger_rows) + 2)
    cases.append(_case("coverage_detects_missing",
                       short["missing_total"], 2))
    cases.append(_case("coverage_missing_not_consistent",
                       short["consistent"], False))
    over = question_coverage(ledger_rows, len(ledger_rows) - 1)
    cases.append(_case("coverage_detects_extra", over["extra_total"], 1))
    single = CommitteeQuestion.from_dict({
        "question_id": "Q-90", "judge_id": "J1", "text": "合成提问",
        "decision": "not_revise"})
    rows, issues = build_question_ledger([single], parsed["panel"], [])
    cases.append(_case("ledger_not_revise_without_reason_pending",
                       rows[0].closure_state, CLOSURE_PENDING))
    cases.append(_case("ledger_not_revise_without_reason_issue",
                       len(issues), 2))
    orphan = CommitteeQuestion.from_dict({
        "question_id": "Q-91", "judge_id": "J1", "text": "合成提问",
        "decision": "revise", "answer": "合成答复"})
    rows, issues = build_question_ledger([orphan], parsed["panel"], [])
    cases.append(_case("ledger_revise_without_revision_invalid",
                       rows[0].closure_state, CLOSURE_INVALID))
    no_answer = CommitteeQuestion.from_dict({
        "question_id": "Q-01", "judge_id": "J1", "text": "合成提问",
        "decision": "revise", "answer": ""})
    rows, _ = build_question_ledger(
        [no_answer], parsed["panel"], parsed["revisions"])
    cases.append(_case("ledger_missing_answer_downgraded",
                       rows[0].closure_state, CLOSURE_PENDING))
    wrong_panel = CommitteeQuestion.from_dict({
        "question_id": "Q-93", "judge_id": "J9", "text": "合成提问",
        "decision": "revise", "answer": "合成答复"})
    rows, issues = build_question_ledger([wrong_panel], parsed["panel"], [])
    cases.append(_case("ledger_unknown_judge_issue", len(issues), 2))

    # ---- E. 修订锚点四级定位 ----
    sections = parsed["thesis"].sections
    cases.append(_case("locate_by_section_id",
                       locate_anchor("C1", "", sections)[0],
                       LOCATE_SECTION_ID))
    cases.append(_case("locate_by_section_number",
                       locate_anchor("2", "", sections)[0],
                       LOCATE_SECTION_NUMBER))
    cases.append(_case("locate_by_section_title",
                       locate_anchor("合成第一章 登记口径", "", sections)[0],
                       LOCATE_SECTION_TITLE))
    cases.append(_case("locate_by_anchor_text",
                       locate_anchor("替代证据一并登记", "", sections)[0],
                       LOCATE_ANCHOR_TEXT))
    cases.append(_case("locate_unmatched",
                       locate_anchor("完全不在终稿中的锚点串", "", sections)[0],
                       LOCATE_UNMATCHED))
    cases.append(_case("locate_empty_anchor",
                       locate_anchor("   ", "", sections)[0], LOCATE_EMPTY))
    cases.append(_case("locate_returns_section_id",
                       locate_anchor("替代证据一并登记", "", sections)[1],
                       "C2"))
    revision_rows, revision_issues = build_revision_closure(
        parsed["revisions"], sections, parsed["questions"])
    cases.append(_case("revision_closure_all_closed", revision_issues, []))
    cases.append(_case("revision_closure_count", len(revision_rows),
                       len(parsed["revisions"])))
    dangling = RevisionRecord.from_dict({
        "revision_id": "R-99", "question_id": "Q-77", "anchor": "替代证据一并登记"})
    rows, issues = build_revision_closure(
        [dangling], sections, parsed["questions"])
    cases.append(_case("revision_dangling_question_invalid",
                       rows[0].closure_state, CLOSURE_INVALID))
    cases.append(_case("revision_dangling_question_flag",
                       rows[0].question_known, False))

    # ---- F. 遗留项消化 ----
    leftover_rows, leftover_issues = build_leftover_closure(
        parsed["leftovers"], sections)
    cases.append(_case("leftover_all_closed", leftover_issues, []))
    cases.append(_case("leftover_closed_count",
                       sum(1 for row in leftover_rows
                           if row.closure_state in CLOSED_CLOSURE_STATES),
                       len(parsed["leftovers"])))
    deferred = MockLeftover.from_dict({
        "leftover_id": "L-90", "summary": "合成遗留",
        "disposition": "deferred", "note": "合成理由：暂缓"})
    rows, issues = build_leftover_closure([deferred], sections)
    cases.append(_case("leftover_deferred_pending",
                       rows[0].closure_state, CLOSURE_PENDING))
    unplaced = MockLeftover.from_dict({
        "leftover_id": "L-91", "summary": "合成遗留",
        "disposition": "absorbed", "anchor": "完全不在终稿中的锚点串"})
    rows, issues = build_leftover_closure([unplaced], sections)
    cases.append(_case("leftover_unplaced_invalid",
                       rows[0].closure_state, CLOSURE_INVALID))
    cases.append(_case("leftover_unplaced_issue", len(issues), 1))
    no_disposition = MockLeftover.from_dict({
        "leftover_id": "L-92", "summary": "合成遗留"})
    rows, issues = build_leftover_closure([no_disposition], sections)
    cases.append(_case("leftover_without_disposition_invalid",
                       rows[0].closure_state, CLOSURE_INVALID))
    upstream_ok = {"available": True, "obligation_total": 3,
                   "unclosed_obligation_keys": ["Q-05"],
                   "obligation_question_ids": ["Q-01", "Q-02", "Q-05"]}
    cross = cross_check_upstream_leftovers(upstream_ok, parsed["leftovers"])
    cases.append(_case("upstream_cross_detects_unregistered",
                       cross["unregistered_ids"], ["Q-05"]))
    cross = cross_check_upstream_leftovers(
        {"available": False}, parsed["leftovers"])
    cases.append(_case("upstream_cross_not_verifiable",
                       cross["verifiable"], False))

    # ---- G. 提交归档 ----
    archive = check_submission_archive(
        parsed["submission"], parsed["priors"],
        parsed["defended_at"], parsed["thesis"].finalized_at)
    cases.append(_case("archive_status_ok", archive.status, STATUS_OK))
    cases.append(_case("archive_version_monotonic",
                       archive.version_monotonic, True))
    cases.append(_case("archive_not_before_defense",
                       archive.not_before_defense, True))
    cases.append(_case("archive_not_before_finalization",
                       archive.not_before_finalization, True))
    cases.append(_case("archive_number_unique", archive.number_unique, True))
    rollback = SubmissionRecord.from_dict({
        "system": "合成学位系统", "system_ref": "SYNTH-SYS-0002",
        "manuscript_number": "SYNTH-THESIS-0002", "version": "v1.0",
        "submitted_at": "2026-11-16T21:00:00+08:00", "status": "submitted"})
    bad = check_submission_archive(rollback, parsed["priors"],
                                   parsed["defended_at"], "2026-11-16T20:30:00+08:00")
    cases.append(_case("archive_detects_version_rollback",
                       bad.version_monotonic, False))
    cases.append(_case("archive_rollback_status_invalid",
                       bad.status, STATUS_INVALID))
    early = SubmissionRecord.from_dict({
        "system": "合成学位系统", "system_ref": "SYNTH-SYS-0003",
        "manuscript_number": "SYNTH-THESIS-0003", "version": "v3.0",
        "submitted_at": "2026-11-16T09:00:00+08:00", "status": "submitted"})
    bad = check_submission_archive(early, parsed["priors"],
                                   parsed["defended_at"], "2026-11-16T20:30:00+08:00")
    cases.append(_case("archive_detects_time_inversion",
                       bad.not_before_defense, False))
    duplicated = SubmissionRecord.from_dict({
        "system": "合成学位系统", "system_ref": "SYNTH-SYS-0004",
        "manuscript_number": "SYNTH-THESIS-0000", "version": "v3.0",
        "submitted_at": "2026-11-16T21:00:00+08:00", "status": "submitted"})
    bad = check_submission_archive(duplicated, parsed["priors"],
                                   parsed["defended_at"], "2026-11-16T20:30:00+08:00")
    cases.append(_case("archive_detects_duplicate_number",
                       bad.number_unique, False))
    missing = SubmissionRecord.from_dict({
        "system": "合成学位系统", "version": "v3.0", "status": "pending"})
    bad = check_submission_archive(missing, parsed["priors"],
                                   parsed["defended_at"], "2026-11-16T20:30:00+08:00")
    cases.append(_case("archive_missing_fields_pending",
                       bad.status, STATUS_PENDING))
    cases.append(_case("archive_missing_fields_listed",
                       "submitted_at" in bad.pending_fields, True))

    chain = build_submission_ledger(parsed["submission"], parsed["priors"])
    verification = verify_submission_ledger(chain)
    cases.append(_case("chain_length", verification["length"],
                       len(parsed["priors"]) + 1))
    cases.append(_case("chain_consistent", verification["consistent"], True))
    tampered = [dict(row) for row in chain]
    tampered[0]["submitted_at"] = "2000-01-01T00:00:00+00:00"
    bad_verification = verify_submission_ledger(tampered)
    cases.append(_case("chain_detects_tampering",
                       bad_verification["consistent"], False))
    cases.append(_case("chain_detects_tampering_seq",
                       bad_verification["mismatched_seqs"], [1, 2, 3]))

    manifest_checks = check_file_manifest(parsed["files"])
    cases.append(_case("manifest_all_match",
                       all(row.sha256_match and row.size_match
                           for row in manifest_checks), True))
    cases.append(_case("manifest_recomputed_equals_declared",
                       manifest_checks[0].recomputed_sha256,
                       manifest_checks[0].declared_sha256))
    wrong_entry = FileEntry.from_dict({
        "name": "x.md", "role": "final_thesis_body", "content": "abc",
        "sha256": "0" * 64, "size_bytes": 3})
    wrong_checks = check_file_manifest([wrong_entry])
    cases.append(_case("manifest_detects_bad_digest",
                       wrong_checks[0].sha256_match, False))
    cross = check_manifest_against_thesis(parsed["files"], sections,
                                          parsed["revisions"])
    cases.append(_case("manifest_cross_consistent",
                       cross["consistent"], True))
    absent = RevisionRecord.from_dict({
        "revision_id": "R-98", "question_id": "Q-01",
        "anchor": "完全不在终稿正文中的锚点串"})
    cross = check_manifest_against_thesis(parsed["files"], sections, [absent])
    cases.append(_case("manifest_cross_detects_missing_anchor",
                       cross["consistent"], False))

    # ---- H. PDF 字节结构与 xref 偏移自校验 ----
    pdf_lines = ["# 合成终稿", "## 合成小节", "第一行正文。", "第二行正文。"]
    document = build_thesis_pdf(
        pdf_lines, title="合成终稿", author="合成作者",
        creation_date="2026-11-16T21:00:00+08:00")
    payload = document.payload
    validation = validate_pdf_bytes(payload)
    cases.append(_case("pdf_header_ok", payload.startswith(b"%PDF-1.4"), True))
    cases.append(_case("pdf_eof_ok",
                       payload.rstrip(b"\r\n \t").endswith(b"%%EOF"), True))
    cases.append(_case("pdf_has_xref", b"\nxref\n" in payload, True))
    cases.append(_case("pdf_validation_all_ok", validation["all_ok"], True))
    cases.append(_case("pdf_offsets_valid",
                       validation["object_offsets_valid"], True))
    cases.append(_case("pdf_offsets_match_scan",
                       validation["offsets_match_scan"], True))
    cases.append(_case("pdf_startxref_valid",
                       validation["startxref_offset_valid"], True))
    cases.append(_case("pdf_page_count_matches",
                       validation["page_count_matches_streams"], True))
    cases.append(_case("pdf_page_count_value", document.page_count, 1))
    cases.append(_case("pdf_xref_equals_offsets",
                       parse_xref(payload)[1] == document.object_offsets, True))
    cases.append(_case("pdf_scan_equals_offsets",
                       scan_object_offsets(payload) == document.object_offsets,
                       True))
    cases.append(_case("pdf_extract_text_nonempty",
                       len(extract_pdf_text(payload)) > 0, True))
    cases.append(_case("pdf_stream_length_consistent",
                       validation["length_fields_consistent"], True))
    corrupted = re.sub(rb"(?m)^(\d{10}) 00000 n $",
                       lambda match: b"0000000001 00000 n ",
                       payload, count=1)
    broken_validation = validate_pdf_bytes(corrupted)
    cases.append(_case("pdf_detects_broken_offset",
                       broken_validation["object_offsets_valid"], False))
    cases.append(_case("pdf_detects_broken_offset_scan",
                       broken_validation["offsets_match_scan"], False))
    cases.append(_case("ascii_roundtrip",
                       ascii_restore(ascii_transliterate("合成 text")), "合成 text"))
    cases.append(_case("pdf_escape_parentheses",
                       pdf_escape("a(b)c\\d"), "a\\(b\\)c\\\\d"))
    wrapped = wrap_for_pdf("中" * 200, 40)
    cases.append(_case("wrap_respects_width",
                       all(_token_width(line) <= 40 for line in wrapped), True))
    cases.append(_case("wrap_keeps_marker_intact",
                       all(ASCII_MARKER_RE.fullmatch(token) is None
                           or token.startswith("[U+")
                           for line in wrapped for token in line.split()),
                       True))

    # ---- I. 总体装配 ----
    bundle = _bundle_for_material(material)
    cases.append(_case("bundle_archived", bundle.overall_state, STATE_ARCHIVED))
    cases.append(_case("bundle_no_issue", bundle.issues, []))
    cases.append(_case("bundle_question_closed",
                       bundle.closed_question_total(), len(parsed["questions"])))
    cases.append(_case("bundle_revision_closed",
                       bundle.closed_revision_total(),
                       len(parsed["revisions"])))
    cases.append(_case("bundle_leftover_closed",
                       bundle.closed_leftover_total(),
                       len(parsed["leftovers"])))
    defective = _deep_copy(material)
    defective["defense"]["minutes_total"] = 5
    bad_bundle = _bundle_for_material(defective)
    cases.append(_case("bundle_detects_question_difference",
                       bad_bundle.overall_state, STATE_NEEDS_REWORK))
    cases.append(_case("bundle_difference_total",
                       bad_bundle.coverage["difference_total"], 2))
    defective = _deep_copy(material)
    defective["revisions"][0]["anchor"] = "完全不在终稿中的锚点串"
    bad_bundle = _bundle_for_material(defective)
    cases.append(_case("bundle_detects_unlocated_revision",
                       bad_bundle.overall_state, STATE_NEEDS_REWORK))
    defective = _deep_copy(material)
    defective["submission"]["submitted_at"] = "2026-11-16T09:00:00+08:00"
    bad_bundle = _bundle_for_material(defective)
    cases.append(_case("bundle_detects_time_inversion",
                       bad_bundle.overall_state, STATE_NEEDS_REWORK))
    markdown = render_thesis_markdown(bundle)
    cases.append(_case("markdown_contains_question_tag",
                       QUESTION_TAG in markdown, True))
    cases.append(_case("markdown_contains_offline_tag",
                       OFFLINE_TAG in markdown, True))
    cases.append(_case("markdown_contains_chapter_body",
                       "登记口径已按冻结协议固化" in markdown, True))
    receipt = render_receipt_markdown(bundle)
    cases.append(_case("receipt_contains_archive_statement",
                       OFFLINE_STATEMENT in receipt, True))
    cases.append(_case("receipt_contains_pending_statement",
                       PENDING_STATEMENT in receipt, True))
    cases.append(_case("pdf_line_needle_strips_marker",
                       pdf_line_needle("## 标题"),
                       re.sub(r"\s+", "", ascii_transliterate("标题"))))
    cases.append(_case("pdf_line_needle_keeps_body",
                       pdf_line_needle("正文一行"),
                       re.sub(r"\s+", "", ascii_transliterate("正文一行"))))
    payload_json = render_final_defense_json(bundle, validation, [])
    cases.append(_case("json_contains_all_ledger_rows",
                       len(payload_json["question_ledger"]),
                       len(parsed["questions"])))
    archive_json = render_submission_archive_json(bundle, [])
    cases.append(_case("archive_json_chain_length",
                       len(archive_json["submission_chain"]),
                       len(parsed["priors"]) + 1))
    return cases


# ---------------------------------------------------------------------------
# 14. 步骤实现
# ---------------------------------------------------------------------------


class Step100(Step):
    """100 final_defense：正式答辩记录、终稿修订闭环与提交归档。"""

    SPEC_NUM = 100  # 与 steps_data.py 的 num=100 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把正式答辩变成可复算的三段闭环加一段归档："
        "一、答辩委员会逐条提问都登记记录行，每条修订要求要么由修订记录"
        "落实、要么登记明确的不修订理由，会议纪要登记的提问总数与记录"
        "条数的差集必须为空；二、每条修订要求都必须能在论文终稿中按"
        "「章节编号 → 章节序号 → 章节标题 → 正文锚点」四级字符串锚点定位"
        "到实际修改；三、上游 099 的模拟答辩遗留义务必须全部在终稿中消化"
        "或明确转入终稿；四、终稿提交必须版本单调、提交时间不早于答辩"
        "时间、稿件编号唯一，随稿文件清单的 SHA-256 由程序独立复算，"
        "历次提交串成可复算的哈希链。输出合法 PDF 1.4 终稿、同名中文"
        "全文、结构化 JSON、答辩记录表 CSV、修订闭环表 CSV、遗留项处置表 "
        "CSV 与提交归档 JSON。本步只记录、核对与归档：不替人答辩、"
        "不替评委提问、不联网提交、不替评委决定是否采纳意见。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: FinalDefenseBundle | None = None
        self.upstream_simulation: dict[str, Any] = {}
        self.upstream_draft: dict[str, Any] = {}
        self.document: PDFDocument | None = None
        self.pdf_validation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}
        self.logical_lines: list[str] = []

    # ---------- 配置 ----------
    def _settings(self) -> dict[str, Any]:
        """从 ctx 读取可覆盖的 PDF 版式参数。"""
        return {
            "line_width": int(self.ctx.config_value(
                "final_defense_pdf_line_width", PDF_LINE_WIDTH)),
            "lines_per_page": int(self.ctx.config_value(
                "final_defense_pdf_lines_per_page", PDF_LINES_PER_PAGE)),
            "font_size": int(self.ctx.config_value(
                "final_defense_pdf_font_size", PDF_FONT_SIZE)),
            "leading": int(self.ctx.config_value(
                "final_defense_pdf_leading", PDF_LEADING)),
            "margin_left": int(self.ctx.config_value(
                "final_defense_pdf_margin_left", PDF_MARGIN_LEFT)),
            "top_y": int(self.ctx.config_value(
                "final_defense_pdf_top_y", PDF_TOP_Y)),
        }

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        """装载 → 三段闭环核对 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_SIMULATION, UPSTREAM_DRAFT])
        payload = load_input(self.ctx)
        self.upstream_simulation = read_upstream_simulation(self.ctx)
        self.upstream_draft = read_upstream_draft(self.ctx)
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_final_defense_bundle(
            self.parsed,
            upstream_simulation=self.upstream_simulation,
            upstream_draft=self.upstream_draft,
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if bundle is None:
            raise PDFBuildError("正式答辩与终稿归档结果未生成，拒绝写出空产物")
        store = self.store
        settings = self._settings()

        self.logical_lines = thesis_logical_lines(bundle)
        self.document = build_thesis_pdf(
            self.logical_lines,
            title=bundle.thesis.title or "Final thesis",
            author=bundle.thesis.candidate or "unrecorded candidate",
            creation_date=bundle.generated_at,
            **settings)
        self.pdf_validation = validate_pdf_bytes(self.document.payload)
        if not self.pdf_validation["all_ok"]:
            failed = [key for key, value in self.pdf_validation.items()
                      if isinstance(value, bool) and not value]
            raise PDFValidationError(
                "PDF 字节级校验未通过：" + ", ".join(failed))

        written: list[_Path] = []
        written.append(store.write_bytes(ARTIFACT_MAIN, self.document.payload))
        written.append(store.write_text(ARTIFACT_MD,
                                        render_thesis_markdown(bundle)))
        written.append(store.write_text(ARTIFACT_RECEIPT_MD,
                                        render_receipt_markdown(bundle)))
        written.append(store.write_csv(
            ARTIFACT_DEFENSE_CSV, defense_record_rows(bundle),
            ("question_id", "judge_id", "judge_name", "question_text",
             "opinion_type", "opinion_type_label", "related_chapters",
             "requirement", "answer", "decision", "not_revise_reason",
             "revision_ids", "closure_state", "closure_label", "detail")))
        written.append(store.write_csv(
            ARTIFACT_REVISION_CSV, revision_closure_rows(bundle),
            ("revision_id", "question_id", "requirement", "section_id",
             "anchor", "change_summary", "locate_status", "locate_label",
             "located_section_id", "question_known", "section_known",
             "closure_state", "closure_label", "detail")))
        written.append(store.write_csv(
            ARTIFACT_LEFTOVER_CSV, leftover_closure_rows(bundle),
            ("leftover_id", "source_question_id", "summary", "disposition",
             "disposition_label", "section_id", "anchor", "note",
             "locate_status", "locate_label", "located_section_id",
             "closure_state", "closure_label", "detail")))

        self.artifact_records = [
            {"path": str(path.relative_to(store.base)).replace("\\", "/"),
             "sha256": io.sha256_file(path),
             "size_bytes": path.stat().st_size}
            for path in written if path.is_file()
        ]
        written.append(store.write_json(
            ARTIFACT_PDF_LAYOUT,
            pdf_layout_record(self.document, self.pdf_validation)))
        written.append(store.write_json(
            ARTIFACT_JSON,
            render_final_defense_json(bundle, self.pdf_validation,
                                      self.artifact_records)))
        written.append(store.write_json(
            ARTIFACT_ARCHIVE_JSON,
            render_submission_archive_json(bundle, self.artifact_records)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST,
            render_self_test_payload(self.selftest_results)))

        self.recomputed = self._verify_from_disk()
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.artifact_records,
                                        self.pdf_validation, self.recomputed)))

        metrics = dict(bundle.metrics)
        metrics["pdf_page_count"] = self.document.page_count
        metrics["pdf_byte_length"] = self.document.byte_length
        metrics["pdf_xref_offset"] = self.document.xref_offset
        metrics["pdf_object_total"] = self.document.object_count
        metrics["artifact_total"] = len(written)
        metrics["selftest_total"] = len(self.selftest_results)
        metrics["selftest_passed"] = sum(
            1 for case in self.selftest_results if case.get("passed"))
        metrics["disk_recompute_consistent"] = bool(
            self.recomputed.get("consistent"))

        note = (f"正式答辩提问 {bundle.metrics['question_total']} 条全部登记"
                f"（已闭环 {bundle.metrics['question_closed_total']} 条，"
                f"与会议纪要差集 {bundle.metrics['question_difference_total']} 条）；"
                f"修订 {bundle.metrics['revision_total']} 条闭环 "
                f"{bundle.metrics['revision_closed_total']} 条；"
                f"遗留项 {bundle.metrics['leftover_total']} 条闭环 "
                f"{bundle.metrics['leftover_closed_total']} 条；"
                f"提交归档状态 {bundle.archive.status}；"
                f"总体状态 {bundle.overall_state}。"
                "本步未联网提交，也未代替评委提问。")
        return self.ctx.result(
            artifacts=written,
            metrics=metrics,
            note=note,
            ok=True,
        )

    # ---------- 磁盘复算 ----------
    def _read_json(self, rel: str) -> dict[str, Any]:
        """读取已写出的 JSON 产物；读不到时返回空 dict。"""
        try:
            return _as_mapping(io.read_json(self.store.resolve(rel)))
        except (FileNotFoundError, OSError, ValueError):
            return {}

    def _verify_from_disk(self) -> dict[str, Any]:
        """从磁盘重新读回产物并复算关键事实（不依赖内存中的中间结果）。"""
        checks: list[dict[str, Any]] = []

        def record(name: str, passed: bool, detail: str) -> None:
            checks.append({"name": name, "passed": bool(passed),
                           "detail": detail})

        pdf_path = self.store.resolve(ARTIFACT_MAIN)
        pdf_payload = b""
        if pdf_path.is_file():
            pdf_payload = pdf_path.read_bytes()
        disk_validation = validate_pdf_bytes(pdf_payload) if pdf_payload else {}
        record("pdf_revalidated_from_disk",
               bool(disk_validation.get("all_ok")),
               f"磁盘复算 PDF 校验 all_ok={disk_validation.get('all_ok')}")
        record("pdf_offsets_match_scan",
               bool(disk_validation.get("offsets_match_scan")),
               "磁盘复算 xref 偏移与独立扫描的对象位置一致")

        md_path = self.store.resolve(ARTIFACT_MD)
        markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
        record("markdown_has_tags",
               all(tag in markdown for tag in
                   (QUESTION_TAG, REVISION_TAG, LEFTOVER_TAG, ARCHIVE_TAG,
                    OFFLINE_TAG, NO_JUDGE_TAG)),
               "同名 .md 中六个机器标记齐备")
        record("markdown_has_scope_statements",
               all(text in markdown for text in
                   (SCOPE_STATEMENT, OFFLINE_STATEMENT, NO_JUDGE_STATEMENT)),
               "同名 .md 中边界声明齐备")

        extracted = extract_pdf_text(pdf_payload) if pdf_payload else []
        joined = re.sub(r"\s+", "", "".join(extracted))
        missing_lines = [line for line in self.logical_lines
                         if line.strip() and pdf_line_needle(line)
                         and pdf_line_needle(line) not in joined]
        record("pdf_content_matches_logical_lines", not missing_lines,
               f"PDF 内容流缺少 {len(missing_lines)} 条逻辑行")

        try:
            defense_rows = io.read_csv(self.store.resolve(ARTIFACT_DEFENSE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            defense_rows = []
        try:
            revision_rows = io.read_csv(self.store.resolve(ARTIFACT_REVISION_CSV))
        except (FileNotFoundError, OSError, ValueError):
            revision_rows = []
        try:
            leftover_rows = io.read_csv(self.store.resolve(ARTIFACT_LEFTOVER_CSV))
        except (FileNotFoundError, OSError, ValueError):
            leftover_rows = []
        ledger_total = len(self.bundle.ledger) if self.bundle else 0
        record("defense_csv_rows_match_ledger",
               len(defense_rows) == ledger_total,
               f"答辩记录表 {len(defense_rows)} 行 / 记录 {ledger_total} 行")
        record("revision_csv_rows_match",
               len(revision_rows) == len(self.bundle.revision_rows)
               if self.bundle else False,
               f"修订闭环表 {len(revision_rows)} 行")
        record("leftover_csv_rows_match",
               len(leftover_rows) == len(self.bundle.leftover_rows)
               if self.bundle else False,
               f"遗留项处置表 {len(leftover_rows)} 行")

        archive_payload = self._read_json(ARTIFACT_ARCHIVE_JSON)
        chain = _as_sequence(archive_payload.get("submission_chain"))
        chain_result = verify_submission_ledger(chain)
        record("archive_chain_reverified", bool(chain_result.get("consistent")),
               f"归档 JSON 中哈希链复算一致={chain_result.get('consistent')}")
        recorded_digests = {
            _as_text(_as_mapping(item).get("path")):
            _as_text(_as_mapping(item).get("sha256"))
            for item in _as_sequence(archive_payload.get("generated_artifacts"))
        }
        digest_mismatch = [name for name, digest in recorded_digests.items()
                           if not (self.store.base / name).is_file()
                           or io.sha256_file(self.store.base / name) != digest]
        record("recorded_digests_match_disk", not digest_mismatch,
               f"登记摘要与磁盘不一致的文件 {len(digest_mismatch)} 个")

        final_payload = self._read_json(ARTIFACT_JSON)
        record("final_json_has_ledger",
               len(_as_sequence(final_payload.get("question_ledger")))
               == ledger_total,
               "结构化 JSON 中的答辩记录行数与内存计算一致")
        record("final_json_has_state",
               _as_text(final_payload.get("overall_state"))
               == (self.bundle.overall_state if self.bundle else ""),
               "结构化 JSON 中的总体状态与内存计算一致")

        consistent = all(item["passed"] for item in checks)
        return {
            "consistent": consistent,
            "checks": checks,
            "check_total": len(checks),
            "failed_total": sum(1 for item in checks if not item["passed"]),
        }

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """基于已写出的产物与真实复算给出验收断言（不少于 10 条）。"""
        bundle = self.bundle
        if bundle is None:
            return [Check("bundle_available", False,
                          "正式答辩与归档结果未生成，拒绝出具任何验收断言")]
        store = self.store
        checks: list[Check] = []

        # 1. 评委问题逐条记录，且与会议纪要口径差集为空
        recorded = len(bundle.ledger)
        checks.append(Check(
            name="committee_questions_recorded_one_by_one",
            passed=(recorded == len(bundle.questions)
                    and bundle.coverage["difference_total"] == 0),
            detail=(f"答辩委员会提问 {len(bundle.questions)} 条，"
                    f"逐条记录 {recorded} 条；与会议纪要登记的 "
                    f"{bundle.minutes_total} 条差集 "
                    f"{bundle.coverage['difference_total']} 条"),
            evidence=ARTIFACT_DEFENSE_CSV))

        # 2. 每条提问的要求都有修订或明确的不修订理由
        unclosed = bundle.unclosed_question_ids()
        checks.append(Check(
            name="every_question_requirement_closed",
            passed=not unclosed,
            detail=(f"已闭环 {bundle.coverage['closed_total']} / "
                    f"{recorded} 条；未闭环提问 {unclosed or '无'}"),
            evidence=ARTIFACT_DEFENSE_CSV))

        # 3. 修订项在终稿中逐条定位到实际修改
        located = [row.revision_id for row in bundle.revision_rows
                   if row.closure_state in CLOSED_CLOSURE_STATES]
        checks.append(Check(
            name="revision_requirements_located_in_thesis",
            passed=(len(located) == len(bundle.revisions)
                    and bool(bundle.revisions)),
            detail=(f"修订 {len(bundle.revisions)} 条，终稿内定位到 "
                    f"{len(located)} 条；定位依据为章节编号/序号/标题/正文锚点"),
            evidence=ARTIFACT_REVISION_CSV))

        # 4. 修订都挂在真实提问上，无悬空修订
        dangling = [row.revision_id for row in bundle.revision_rows
                    if not row.question_known]
        checks.append(Check(
            name="no_dangling_revision_reference",
            passed=not dangling,
            detail=f"悬空修订 {dangling or '无'}；每条修订都挂在已记录的提问上",
            evidence=ARTIFACT_REVISION_CSV))

        # 5. 模拟答辩遗留项全部消化或明确转入终稿
        leftover_closed = bundle.closed_leftover_total()
        checks.append(Check(
            name="mock_defense_leftovers_digested",
            passed=(leftover_closed == len(bundle.leftovers)
                    and bool(bundle.leftovers) or not bundle.leftovers),
            detail=(f"遗留项 {len(bundle.leftovers)} 条，终稿承接 "
                    f"{leftover_closed} 条；处置方式逐条登记"),
            evidence=ARTIFACT_LEFTOVER_CSV))

        # 6. 与上游 099 的遗留项对照结论可复核
        cross = bundle.upstream_leftover_check
        cross_ok = (bool(cross.get("verifiable"))
                    and not _as_text_list(cross.get("unregistered_ids"))
                    and not _as_text_list(cross.get("untraceable_source_ids")))
        checks.append(Check(
            name="upstream_099_leftover_crosscheck_reported",
            passed=cross_ok,
            detail=(f"上游 099 对照：{cross.get('detail', '（无）')}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 7. 终稿版本号相对历史提交严格单调
        checks.append(Check(
            name="submission_version_monotonic",
            passed=bool(bundle.archive.version_monotonic),
            detail=(f"本次终稿版本 {bundle.archive.version_raw}，"
                    f"历史最高 {version_text(bundle.archive.highest_prior_version)}；"
                    f"单调={bundle.archive.version_monotonic}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 8. 提交时间不早于答辩时间
        checks.append(Check(
            name="submission_not_before_defense",
            passed=bool(bundle.archive.not_before_defense),
            detail=(f"答辩时间 {bundle.defended_at}，提交时间 "
                    f"{bundle.submission.submitted_at}；"
                    f"时序合法={bundle.archive.not_before_defense}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 9. 提交时间不早于终稿定稿时间
        checks.append(Check(
            name="submission_not_before_finalization",
            passed=bool(bundle.archive.not_before_finalization),
            detail=(f"终稿定稿时间 {bundle.thesis.finalized_at}，提交时间 "
                    f"{bundle.submission.submitted_at}；"
                    f"时序合法={bundle.archive.not_before_finalization}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 10. 稿件编号在全部提交记录中唯一
        checks.append(Check(
            name="manuscript_number_unique",
            passed=bool(bundle.archive.number_unique),
            detail=(f"稿件编号 {bundle.submission.manuscript_number or '（未登记）'}；"
                    f"重复 {bundle.archive.duplicate_numbers or '无'}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 11. 文件清单 SHA-256 由程序独立复算并逐条一致
        manifest_ok = bool(bundle.manifest_checks) and all(
            row.sha256_match and row.size_match for row in bundle.manifest_checks)
        checks.append(Check(
            name="manifest_sha256_recomputed_matches",
            passed=manifest_ok,
            detail=(f"随稿文件 {len(bundle.manifest_checks)} 份，"
                    f"摘要与字节数全部复算一致={manifest_ok}；"
                    f"{bundle.manifest_cross.get('detail', '')}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 12. 提交记录哈希链可独立复算
        checks.append(Check(
            name="submission_ledger_hash_chain_verified",
            passed=bool(bundle.chain_verification.get("consistent")),
            detail=(f"哈希链 {bundle.chain_verification.get('length', 0)} 条；"
                    f"{bundle.chain_verification.get('detail', '')}"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 13. 主产物 PDF 的字节结构在磁盘上重新校验通过
        pdf_path = store.resolve(ARTIFACT_MAIN)
        disk_payload = pdf_path.read_bytes() if pdf_path.is_file() else b""
        disk_validation = validate_pdf_bytes(disk_payload) if disk_payload else {}
        checks.append(Check(
            name="main_pdf_valid_on_disk",
            passed=(bool(disk_validation.get("all_ok"))
                    and disk_validation.get("page_count_matches_streams", False)
                    and bool(disk_validation.get("offsets_match_scan"))),
            detail=(f"主产物 {len(disk_payload)} 字节；"
                    f"%PDF- 头={disk_validation.get('header_ok')}，"
                    f"xref 偏移与对象实际位置一致="
                    f"{disk_validation.get('offsets_match_scan')}，"
                    f"页数={disk_validation.get('page_count_declared')}"),
            evidence=ARTIFACT_MAIN))

        # 14. PDF 内容流与同名 .md 逐行对应
        joined = re.sub(r"\s+", "", "".join(extract_pdf_text(disk_payload)))
        missing_lines = [
            line for line in self.logical_lines
            if line.strip() and pdf_line_needle(line)
            and pdf_line_needle(line) not in joined]
        checks.append(Check(
            name="pdf_content_matches_markdown_fulltext",
            passed=not missing_lines,
            detail=(f"PDF 逻辑行 {len(self.logical_lines)} 条，"
                    f"未能在内容流中逐行对应 {len(missing_lines)} 条"),
            evidence=ARTIFACT_MD))

        # 15. 同名 .md 全文非空且含答辩记录、修订闭环与提交回执
        md_path = store.resolve(ARTIFACT_MD)
        markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
        checks.append(Check(
            name="markdown_fulltext_contains_all_sections",
            passed=(len(markdown) > 0
                    and "附录 A 答辩记录" in markdown
                    and "附录 B 修订项闭环表" in markdown
                    and "附录 D 论文终稿提交回执与归档" in markdown),
            detail=(f"同名 .md {len(markdown)} 字符，含答辩记录、修订闭环表"
                    "与提交回执三个部分"),
            evidence=ARTIFACT_MD))

        # 16. 答辩记录表 CSV 与逐条记录一致
        try:
            defense_rows = io.read_csv(store.resolve(ARTIFACT_DEFENSE_CSV))
        except (FileNotFoundError, OSError, ValueError):
            defense_rows = []
        checks.append(Check(
            name="defense_record_csv_matches_ledger",
            passed=(len(defense_rows) == len(bundle.ledger)
                    and bool(defense_rows)),
            detail=(f"答辩记录表 {len(defense_rows)} 行 / "
                    f"逐条记录 {len(bundle.ledger)} 行"),
            evidence=ARTIFACT_DEFENSE_CSV))

        # 17. 修订闭环表 CSV 与修订逐条定位一致
        try:
            revision_rows = io.read_csv(store.resolve(ARTIFACT_REVISION_CSV))
        except (FileNotFoundError, OSError, ValueError):
            revision_rows = []
        checks.append(Check(
            name="revision_closure_csv_matches_revisions",
            passed=(len(revision_rows) == len(bundle.revision_rows)
                    and bool(revision_rows)),
            detail=(f"修订闭环表 {len(revision_rows)} 行 / "
                    f"修订 {len(bundle.revision_rows)} 条"),
            evidence=ARTIFACT_REVISION_CSV))

        # 18. 提交归档 JSON 同时登记哈希链、清单复算与实际产物摘要
        archive_payload = self._read_json(ARTIFACT_ARCHIVE_JSON)
        chain_rows = _as_sequence(archive_payload.get("submission_chain"))
        artifact_rows = _as_sequence(
            archive_payload.get("generated_artifacts"))
        checks.append(Check(
            name="submission_archive_json_complete",
            passed=(bool(chain_rows) and bool(artifact_rows)
                    and bool(_as_sequence(archive_payload.get(
                        "manifest_checks")))),
            detail=(f"提交归档 JSON 登记哈希链 {len(chain_rows)} 条、"
                    f"产物摘要 {len(artifact_rows)} 个、"
                    f"清单复算 {len(_as_sequence(archive_payload.get('manifest_checks')))} 条"),
            evidence=ARTIFACT_ARCHIVE_JSON))

        # 19. 边界声明在产物中可检索
        final_payload = self._read_json(ARTIFACT_JSON)
        checks.append(Check(
            name="scope_statements_declared_in_artifacts",
            passed=(OFFLINE_STATEMENT in markdown
                    and NO_JUDGE_STATEMENT in markdown
                    and OFFLINE_TAG in markdown
                    and NO_JUDGE_TAG in markdown
                    and len(_as_text_list(final_payload.get("disclaimers"))) >= 5),
            detail=("产物中明确声明未联网提交、未代替评委提问；"
                    f"结构化报告声明条目 "
                    f"{len(_as_text_list(final_payload.get('disclaimers')))} 条"),
            evidence=ARTIFACT_JSON))

        # 20. 人工闸门状态被如实登记
        checks.append(Check(
            name="human_gate_state_recorded",
            passed=(bundle.human_gate_state in (HUMAN_CONFIRMED,
                                                 HUMAN_AWAITING)
                    and _as_text(final_payload.get("human_gate_state"))
                    == bundle.human_gate_state),
            detail=(f"人工确认状态 {bundle.human_gate_state}；"
                    f"确认人 {bundle.human_confirmed_by or '（未登记）'}；"
                    "程序只登记人工确认，不代替人工确认"),
            evidence=ARTIFACT_JSON))

        # 21. 磁盘复算一致
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=bool(self.recomputed.get("consistent")),
            detail=(f"磁盘复算 {self.recomputed.get('check_total', 0)} 项，"
                    f"失败 {self.recomputed.get('failed_total', 0)} 项"),
            evidence=ARTIFACT_VERIFICATION))

        # 22. 内嵌自测全部通过且数量达标
        failed_cases = [case.get("name") for case in self.selftest_results
                        if not case.get("passed")]
        checks.append(Check(
            name="embedded_selftest_all_passed",
            passed=(len(self.selftest_results) >= 40 and not failed_cases),
            detail=(f"内嵌自测 {len(self.selftest_results) - len(failed_cases)}"
                    f"/{len(self.selftest_results)} 通过；"
                    f"失败用例 {failed_cases or '无'}"),
            evidence=ARTIFACT_SELFTEST))

        # 23. 终稿章节覆盖上游 097 整合稿（上游不可用时如实记不可核对）
        coverage = bundle.upstream_chapter_coverage
        coverage_ok = (not bool(coverage.get("verifiable"))
                       or bool(coverage.get("consistent")))
        checks.append(Check(
            name="final_thesis_covers_upstream_draft",
            passed=coverage_ok,
            detail=f"上游 097 章节覆盖：{coverage.get('detail', '（无）')}",
            evidence=ARTIFACT_JSON))
        return checks


# ---------------------------------------------------------------------------
# 15. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 100 final_defense：正式答辩记录、终稿修订闭环与提交归档")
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


STEP_CLASS = Step100


if __name__ == "__main__":
    _sys.exit(main())
