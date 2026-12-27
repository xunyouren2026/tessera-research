# -*- coding: utf-8 -*-
"""步骤 098/100 · defense_slides：准备答辩 PPT（问题—方法—贡献—局限）。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=98 记录，本模块不另写一套）：
    职责  : 准备答辩 PPT：问题—方法—贡献—局限
    输入  : 097（学位论文整合稿）
    输出  : 答辩 slides
    产物  : outputs/098_slides.pdf（合法 PDF 1.4，纯标准库装配，一页一张幻灯片）
    验收  : 结构四段式；一页一事；局限单独成页；时长可控
    关联  : researchkit defense.slides（H2 slide_build）

本模块把「准备答辩 slides」这一科研职责，转成四组**可复算、可核对、可留痕**
的判定（全部由输入材料与上游 097 产物推出，不含任何写死的学术内容）：

    1. **结构四段式**（``audit_structure``）：问题 → 方法 → 贡献 → 局限四段必须
       齐全、顺序正确、且每段在版面上连续（不得被别段打断）。缺段、错序、
       段被穿插各记一条阻断性问题。
    2. **一页一事**（``audit_single_topic``）：每页只允许承载一个主题。判定
       方式是**归属度比对**——把该页每条要点分别与四段的词表求覆盖度，若某条
       要点归属到别段的覆盖度明显高于本页所属段（超过归属阈值且超出归属边界），
       即判该页混入两个主题；单页要点数超过上限同样判不合格。
    3. **局限单独成页**（``audit_limitation_isolated``）：必须至少有一页专讲
       局限；局限页不得夹带他段内容，他页不得夹带局限内容；局限页不得被别页
       拆散。三条分别留码，便于作者按条修订。
    4. **时长可控**（``audit_timing``）：按每页讲稿词数 ÷ 语速估算用时，逐页
       与「单页上限」比对、累计与「总时长上限」比对；超限即判不合格，并给出
       **需要压缩的页**（按可压缩余量降序、贪心累积到补齐缺口为止，算法可复算）。

程序不做、也绝不伪装做的事：
    * 不替作者写研究结论、不编造实验数据、不发明问题/方法/贡献/局限；
    * 不把「四段齐全」说成「答辩一定通过」：本步只做结构层核对与时长估算；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记；
    * 不伪造上游 097 学位论文整合稿：上游缺失时如实记为不可用；
    * 不代替作者上台讲、不代替评委提问、不代替作者承诺研究贡献成立。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 098_defense_slides/s098_defense_slides.py --self-test
    python 098_defense_slides/s098_defense_slides.py --selftest
    python -m research_agent run 098 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys as _sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（098_defense_slides/），不是 Python 包。
# 加入项目根，使本文件独立运行 `--self-test` 时仍能导入框架。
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

STEP_NUM = 98
SLUG = "defense_slides"

# 主产物名严格取自规格（PDF 产物）。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel          # 098_slides.pdf
ARTIFACT_MD = "098_slides.md"                           # 同名讲稿全文
ARTIFACT_JSON = "098_defense_slides.json"               # 结构化答辩稿报告
ARTIFACT_TIMING_CSV = "098_slide_timing.csv"            # 逐页时长表
ARTIFACT_STRUCT_CSV = "098_structure_audit.csv"         # 逐页结构核对表
ARTIFACT_SELFTEST = "098_self_test.json"                # 内嵌自测记录
ARTIFACT_VERIFICATION = "098_verification.json"         # 核验记录

INPUT_NAME = "098_input"

# 可选上游：097 学位论文整合稿（PDF 单文件产物）。
UPSTREAM_STEP = 97

# ---------------------------------------------------------------------------
# 四段式受控枚举（答辩稿的段落顺序即验收口径）
# ---------------------------------------------------------------------------

SECTION_QUESTION = "question"
SECTION_METHOD = "method"
SECTION_CONTRIBUTION = "contribution"
SECTION_LIMITATION = "limitation"

# 验收要求的四段及其规范顺序（顺序不可交换）。
REQUIRED_SECTIONS: tuple[str, ...] = (
    SECTION_QUESTION,
    SECTION_METHOD,
    SECTION_CONTRIBUTION,
    SECTION_LIMITATION,
)

# 段落显示名（结构性标签，不是学术内容）。
SECTION_LABELS: dict[str, str] = {
    SECTION_QUESTION: "问题",
    SECTION_METHOD: "方法",
    SECTION_CONTRIBUTION: "贡献",
    SECTION_LIMITATION: "局限",
}

# 段落别名归一化表：把作者常见的写法收敛到受控枚举。
SECTION_ALIASES: dict[str, str] = {
    "question": SECTION_QUESTION,
    "questions": SECTION_QUESTION,
    "problem": SECTION_QUESTION,
    "research_question": SECTION_QUESTION,
    "问题": SECTION_QUESTION,
    "研究问题": SECTION_QUESTION,
    "method": SECTION_METHOD,
    "methods": SECTION_METHOD,
    "methodology": SECTION_METHOD,
    "approach": SECTION_METHOD,
    "方法": SECTION_METHOD,
    "研究方法": SECTION_METHOD,
    "contribution": SECTION_CONTRIBUTION,
    "contributions": SECTION_CONTRIBUTION,
    "contribution_claims": SECTION_CONTRIBUTION,
    "贡献": SECTION_CONTRIBUTION,
    "主要贡献": SECTION_CONTRIBUTION,
    "limitation": SECTION_LIMITATION,
    "limitations": SECTION_LIMITATION,
    "limitation_and_outlook": SECTION_LIMITATION,
    "局限": SECTION_LIMITATION,
    "局限性": SECTION_LIMITATION,
    "局限与展望": SECTION_LIMITATION,
}

# ---------------------------------------------------------------------------
# 问题码（阻断级 error / 提示级 warning）
# ---------------------------------------------------------------------------

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

CODE_UNKNOWN_SECTION = "UNKNOWN_SECTION"
CODE_MISSING_SECTION = "MISSING_SECTION"
CODE_SECTION_ORDER_INVALID = "SECTION_ORDER_INVALID"
CODE_SECTION_INTERLEAVED = "SECTION_INTERLEAVED"
CODE_MIXED_TOPIC_PAGE = "MIXED_TOPIC_PAGE"
CODE_PAGE_OVERLOADED = "PAGE_OVERLOADED"
CODE_EMPTY_PAGE = "EMPTY_PAGE"
CODE_TITLE_SECTION_MISMATCH = "TITLE_SECTION_MISMATCH"
CODE_LIMITATION_PAGE_MISSING = "LIMITATION_PAGE_MISSING"
CODE_LIMITATION_MIXED = "LIMITATION_MIXED_WITH_OTHER"
CODE_LIMITATION_SPLIT = "LIMITATION_SPLIT"
CODE_SPEECH_SCRIPT_MISSING = "SPEECH_SCRIPT_MISSING"
CODE_PAGE_TIME_EXCEEDED = "PAGE_TIME_EXCEEDED"
CODE_TOTAL_TIME_EXCEEDED = "TOTAL_TIME_EXCEEDED"
CODE_SLIDE_COUNT_EXCEEDED = "SLIDE_COUNT_EXCEEDED"
CODE_DUPLICATE_TOPIC_PAGE = "DUPLICATE_TOPIC_PAGE"
CODE_UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"

# ---------------------------------------------------------------------------
# 机器可检索标记（ASCII，便于在 PDF 字节中直接检索）
# ---------------------------------------------------------------------------

STRUCTURE_TAG = ("DEFENSE-DECK-STRUCTURE: FOUR-SECTIONS "
                 "QUESTION-METHOD-CONTRIBUTION-LIMITATION")
ONE_TOPIC_TAG = "ONE-TOPIC-PER-PAGE: EACH PAGE CARRIES EXACTLY ONE TOPIC"
LIMITATION_TAG = ("LIMITATION-ISOLATED: LIMITATION GETS ITS OWN PAGE "
                  "AND NEVER MIXES WITH OTHER SECTIONS")
TIMING_TAG = ("TIMING-BUDGET: ESTIMATED SPEAKING TIME MUST FIT THE "
              "SESSION BUDGET")

SYNTHETIC_STATEMENT = (
    "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE："
    "本产物由合成自检材料生成，仅用于验证代码路径，不构成任何研究证据。"
)
SCOPE_STATEMENT = (
    "本程序只做答辩稿的**结构层核对与时长估算**（四段式、一页一事、"
    "局限单独成页、时长可控），不评价学术贡献是否成立，"
    "也不替作者撰写答辩讲稿结论。"
)
UPSTREAM_STATEMENT = (
    "上游 097 学位论文整合稿的可用性按实际读取情况如实记录："
    "缺失时记为不可用，不以任何方式推断或补写其内容。"
)

# ---------------------------------------------------------------------------
# 数据血缘标记
# ---------------------------------------------------------------------------

DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 人工闸门状态（本步是答辩准备类步骤，必须由作者确认讲稿）。
HUMAN_CONFIRMED = "confirmed"
HUMAN_AWAITING = "awaiting_confirmation"

# 总体状态。
STATE_READY = "ready_for_defense"
STATE_NEEDS_REWORK = "needs_rework"

# ---------------------------------------------------------------------------
# 版面整理方式（作者可选择是否由程序按四段重排）
# ---------------------------------------------------------------------------

ORDER_AS_LISTED = "as_listed"
ORDER_BY_SECTION = "by_section"
ALLOWED_ORDER_MODES: tuple[str, ...] = (ORDER_AS_LISTED, ORDER_BY_SECTION)

# ---------------------------------------------------------------------------
# 默认方法学参数（均可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

DEFAULT_TOTAL_MINUTES = 15.0
DEFAULT_MINUTES_PER_SLIDE = 2.0
DEFAULT_WORDS_PER_MINUTE = 130
DEFAULT_MAX_SLIDES = 20
DEFAULT_MAX_BULLETS_PER_SLIDE = 5

# 归属阈值：一条要点归属到别段所需达到的最低覆盖度。
ATTRIBUTION_MIN_COVERAGE = 0.30
# 归属边界：别段覆盖度必须比本页所属段高出这个差值才算「混入别段」。
ATTRIBUTION_MARGIN = 0.20
# 归属可靠度：低于此覆盖度视为归属不可判定（只登记，不判不合格）。
ATTRIBUTION_RELIABLE = 0.34
# 外来要点判定：某条要点被另一个要点的词池「几乎完整包含」时，
# 视为该要点是从别处搬来的内容（覆盖度阈值）。
FOREIGN_CONTAINMENT_MIN = 0.85

# 时长比较容差（分钟）。
TIME_EPSILON = 1e-9

# ---------------------------------------------------------------------------
# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 10
PDF_TITLE_FONT_SIZE = 15
PDF_META_FONT_SIZE = 8
PDF_LEADING = 15
PDF_MARGIN_LEFT = 54
PDF_TOP_Y = 720
PDF_LINE_WIDTH = 92
PDF_LINES_PER_PAGE = 44
PDF_PRODUCER = "research_agent stdlib pdf14 (step098 defense_slides)"

PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% step098 defense slides; stdlib-pdf-1.4; "
               b"ascii-transliterated content; full script in companion .md\n")
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_FONT_BOLD_BODY = (b"<< /Type /Font /Subtype /Type1 "
                      b"/BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
# 拉丁词 + 连续 CJK 串；CJK 串另按字符二元组展开（见 content_tokens）。
TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*|[㐀-䶿一-鿿]+")
CJK_RE = re.compile(r"[㐀-䶿一-鿿]")
CJK_BIGRAM_RE = re.compile(r"[㐀-䶿一-鿿]{2}")
LATIN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*")
TITLE_PUNCT_RE = re.compile(r"[\s:：.。,，;；、·•\-—–_/\\()（）\[\]【】]+")
UNICODE_TAG_RE = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
ASCII_MARKER_RE = re.compile(r"\[U\+[0-9A-Fa-f]{4,8}\]")
STARTXREF_RE = re.compile(rb"startxref\s+(\d+)")
TJ_PATTERN = re.compile(rb"\((?:\\.|[^()\\])*\)\s*Tj")
SECTION_HEADER_RE = re.compile(r"^#{2,3}\s+")
BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)、])\s*")

# 英文停用词与超短词在词表比对时剔除（避免「共性词」造成误判）。
STOPWORDS: frozenset[str] = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "are", "was",
    "were", "has", "have", "had", "not", "but", "its", "our", "their",
    "they", "them", "there", "these", "those", "which", "while", "will",
    "would", "could", "should", "been", "being", "into", "than", "then",
    "when", "where", "what", "who", "how", "why", "all", "any", "can",
    "may", "might", "must", "out", "over", "under", "such", "only", "own",
    "same", "each", "more", "most", "other", "also", "both", "some", "per",
    "via", "used", "using", "given", "about", "across", "after", "before",
    "between", "within", "without", "one", "two", "three", "first",
    "second", "third", "does", "did", "doing", "done", "here", "more",
})


# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序侧错误」
# ---------------------------------------------------------------------------


class SlidesSchemaError(ValueError):
    """输入材料的顶层结构不符合 schema（不是对象、缺少必需分区等）。"""


class PointStructureError(ValueError):
    """论文要点列表结构非法（编号重复、缺标题、缺要点、段落未知等）。"""


class TalkScriptError(ValueError):
    """讲稿要点分区结构非法（类型不符、指向不存在的要点等）。"""


class ConstraintError(ValueError):
    """答辩约束（总时长、单页上限、语速、页数上限）不合法。"""


class AuditError(ValueError):
    """结构核对过程内部一致性被破坏（程序侧问题）。"""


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


def _as_float(value: Any, default: float = 0.0) -> float:
    """把数值/数字串收敛为 float；失败时返回 default。"""
    if isinstance(value, bool):
        return float(default)
    if isinstance(value, (int, float)):
        return float(value)
    text = _as_text(value).strip()
    try:
        return float(text)
    except ValueError:
        return float(default)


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
    """把字符串或序列收敛为字符串列表（去空白、去空串、去重复保序）。

    字符串按**逗号**切分（与项目内其它步骤一致的登记口径）；讲稿要点这类
    以行为单位的登记由 ``_as_line_list`` 单独处理。
    """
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


def _as_line_list(value: Any) -> list[str]:
    """把字符串或序列收敛为「行」列表（按换行切分，去空白、去空串、保序）。

    讲稿要点与上屏要点都以行为单位登记，因此这里按换行切分，而不是按逗号
    切分——一句英文讲稿里的逗号不是条目分隔符。
    """
    if isinstance(value, str):
        parts = value.split("\n")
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


def _relative_to_root(path: Any) -> str:
    """把绝对路径折成相对项目根的展示路径。"""
    try:
        return str(_Path(path).resolve().relative_to(PROJECT_ROOT)).replace(
            "\\", "/")
    except (ValueError, OSError, TypeError):
        return _as_text(path).replace("\\", "/")


def _percentile(sorted_values: Sequence[float], fraction: float) -> float:
    """线性插值分位数（输入必须已排序）；空序列返回 0.0。"""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = min(max(fraction, 0.0), 1.0) * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[int(position)])
    weight = position - lower
    return (float(sorted_values[lower]) * (1.0 - weight)
            + float(sorted_values[upper]) * weight)


def _mean(values: Sequence[float]) -> float:
    """算术平均；空序列返回 0.0。"""
    if not values:
        return 0.0
    return sum(float(item) for item in values) / len(values)


def _sample_std(values: Sequence[float]) -> float:
    """样本标准差（n-1 分母）；样本不足 2 个时返回 0.0。"""
    if len(values) < 2:
        return 0.0
    average = _mean(values)
    variance = sum((float(item) - average) ** 2 for item in values) \
        / (len(values) - 1)
    return math.sqrt(variance)


# ---------------------------------------------------------------------------
# 3. 文本规范化、词元、归属度与时长估算内核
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
    """把文本切成词元集合（拉丁词 + 连续 CJK 串，统一小写）。"""
    return {match.group(0).casefold()
            for match in TOKEN_RE.finditer(fold_unicode(value))}


def token_list(value: Any) -> list[str]:
    """把文本切成词元列表（保序，供词频统计使用）。"""
    return [match.group(0).casefold()
            for match in TOKEN_RE.finditer(fold_unicode(value))]


def content_tokens(value: Any) -> set[str]:
    """抽取「可用于跨段归属比对」的实义词元。

    规则（公开写明，便于复算）：
      * 拉丁词：长度 >= 3 且不在停用词表内；
      * CJK：按字符二元组（bigram）展开，单字 CJK 串保留该单字；
      * 全部小写。
    这样做的目的是让「方法页的一句说明」与「方法段的词表」能产生可比较的
    覆盖度，同时避免「的、了、和」这类共性字造成误判。
    """
    tokens: set[str] = set()
    for token in token_set(value):
        if CJK_RE.search(token):
            if len(token) == 1:
                tokens.add(token)
                continue
            for index in range(len(token) - 1):
                tokens.add(token[index:index + 2])
            tokens.add(token)
            continue
        if len(token) < 3 or token in STOPWORDS:
            continue
        tokens.add(token)
    return tokens


def token_coverage(needle: set[str], haystack: set[str]) -> float:
    """覆盖度：needle 中出现在 haystack 里的词元占比。

    needle 为空时定义为 0.0（无从判定），haystack 为空时同样为 0.0。
    """
    if not needle or not haystack:
        return 0.0
    return len(needle & haystack) / len(needle)


def jaccard(left: Iterable[Any], right: Iterable[Any]) -> float:
    """两个集合的 Jaccard 相似度；并集为空时定义为 0.0。"""
    set_a, set_b = set(left), set(right)
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def containment(left: Iterable[Any], right: Iterable[Any]) -> float:
    """包含度：交集大小除以较小集合大小；任一为空时定义为 0.0。"""
    set_a, set_b = set(left), set(right)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / min(len(set_a), len(set_b))


def levenshtein(left: Any, right: Any) -> int:
    """经典编辑距离（滚动 DP 矩阵），用于近似串比较。"""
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


def shingle_set(value: Any, size: int = 3) -> set[str]:
    """把文本切成字符 n-gram 集合（用于近似重复标题检测）。"""
    if size < 1:
        raise ValueError(f"shingle 长度必须为正整数，收到 {size}")
    text = compact_text(value)
    if not text:
        return set()
    if len(text) <= size:
        return {text}
    return {text[index:index + size] for index in
            range(len(text) - size + 1)}


def shingle_similarity(left: Any, right: Any, size: int = 3) -> float:
    """两段文本的字符 n-gram Jaccard 相似度。"""
    return jaccard(shingle_set(left, size), shingle_set(right, size))


def term_frequencies(value: Any) -> dict[str, int]:
    """词频表：拉丁词按词、CJK 按连续串统计。"""
    counts: dict[str, int] = {}
    for token in token_list(value):
        counts[token] = counts.get(token, 0) + 1
    return counts


def cosine_similarity(left: Any, right: Any) -> float:
    """两段文本的词频余弦相似度（零向量时定义为 0.0）。"""
    vec_a, vec_b = term_frequencies(left), term_frequencies(right)
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a) & set(vec_b)
    dot = sum(vec_a[token] * vec_b[token] for token in common)
    norm_a = math.sqrt(sum(value * value for value in vec_a.values()))
    norm_b = math.sqrt(sum(value * value for value in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def split_paragraphs(value: Any) -> list[str]:
    """按空行把正文切成段落；无空行时退化为按行切分。"""
    text = _as_text(value).strip()
    if not text:
        return []
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n+", text)]
    chunks = [chunk for chunk in chunks if chunk]
    if len(chunks) <= 1:
        chunks = [chunk.strip() for chunk in text.splitlines()
                  if chunk.strip()]
    return chunks


def strip_bullet_marker(value: Any) -> str:
    """去掉要点行首的 ``-`` / ``*`` / ``1.`` 等项目符号前缀。"""
    return BULLET_PREFIX_RE.sub("", _as_text(value)).strip()


def count_speech_units(value: Any) -> int:
    """估算讲稿的「语速单位」数。

    中文按字符计（每个汉字算一个语速单位），英文按单词计（连续字母数字串
    算一个单位），标点不计数。这个口径写在产物里，便于人工复核时长估算。
    """
    text = _as_text(value)
    if not text.strip():
        return 0
    units = len(CJK_RE.findall(text))
    units += len(LATIN_WORD_RE.findall(text))
    return units


def estimate_minutes(speech_units: int, words_per_minute: int) -> float:
    """按语速把语速单位换算成分钟（保留 4 位小数）。"""
    if words_per_minute <= 0:
        raise ConstraintError(
            f"语速必须是正整数，收到 {words_per_minute}")
    return _round(float(speech_units) / float(words_per_minute))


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
    text = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"无法解析的时间戳：{raw!r}") from exc


def utc_now_iso() -> str:
    """当前 UTC 时间（秒精度 ISO 字符串）。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def contains_any_marker(text: Any, markers: Sequence[str]) -> list[str]:
    """返回文本中命中的标注词列表（大小写不敏感、保序去重）。"""
    lowered = _as_text(text).casefold()
    hits: list[str] = []
    for marker in markers:
        token = _as_text(marker).strip()
        if token and token.casefold() in lowered and token not in hits:
            hits.append(token)
    return hits


def normalize_section(value: Any) -> str:
    """把段落名收敛到受控枚举；无法识别时原样返回（小写去空白）。"""
    raw = _as_text(value).strip()
    if not raw:
        return ""
    key = raw.casefold().replace(" ", "_").replace("-", "_")
    if key in SECTION_ALIASES:
        return SECTION_ALIASES[key]
    return key


def section_label(section: str) -> str:
    """段落显示名；未知段落回退为原名。"""
    return SECTION_LABELS.get(section, section)


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class DeckConstraints:
    """答辩时长与版面约束（总时长、单页上限、语速、页数上限、要点数上限）。"""

    total_minutes: float = DEFAULT_TOTAL_MINUTES
    minutes_per_slide: float = DEFAULT_MINUTES_PER_SLIDE
    words_per_minute: int = DEFAULT_WORDS_PER_MINUTE
    max_slides: int = DEFAULT_MAX_SLIDES
    max_bullets_per_slide: int = DEFAULT_MAX_BULLETS_PER_SLIDE
    order_mode: str = ORDER_AS_LISTED

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_minutes": _round(self.total_minutes),
            "minutes_per_slide": _round(self.minutes_per_slide),
            "words_per_minute": int(self.words_per_minute),
            "max_slides": int(self.max_slides),
            "max_bullets_per_slide": int(self.max_bullets_per_slide),
            "order_mode": self.order_mode,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeckConstraints":
        data = _as_mapping(payload)
        return cls(
            total_minutes=_as_float(data.get("total_minutes"),
                                    DEFAULT_TOTAL_MINUTES),
            minutes_per_slide=_as_float(data.get("minutes_per_slide"),
                                        DEFAULT_MINUTES_PER_SLIDE),
            words_per_minute=_as_int(data.get("words_per_minute"),
                                     DEFAULT_WORDS_PER_MINUTE),
            max_slides=_as_int(data.get("max_slides"), DEFAULT_MAX_SLIDES),
            max_bullets_per_slide=_as_int(
                data.get("max_bullets_per_slide"),
                DEFAULT_MAX_BULLETS_PER_SLIDE),
            order_mode=_as_text(data.get("order_mode")).strip()
            or ORDER_AS_LISTED,
        )


@dataclass
class ThesisPoint:
    """论文整合稿里的一条要点（尚未变成幻灯片）。"""

    point_id: str = ""
    section: str = SECTION_QUESTION
    topic: str = ""
    title: str = ""
    bullets: list[str] = field(default_factory=list)
    source: str = ""
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "point_id": self.point_id,
            "section": self.section,
            "section_label": section_label(self.section),
            "topic": self.topic,
            "title": self.title,
            "bullets": list(self.bullets),
            "bullet_total": len(self.bullets),
            "source": self.source,
            "order": self.order,
            "point_sha256": sha256_text(self.point_id + "|" + self.topic),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ThesisPoint":
        data = _as_mapping(payload)
        return cls(
            point_id=_as_text(data.get("point_id")).strip(),
            section=normalize_section(data.get("section")),
            topic=normalize_space(data.get("topic")),
            title=normalize_space(data.get("title")),
            bullets=[strip_bullet_marker(item)
                     for item in _as_line_list(data.get("bullets"))],
            source=normalize_space(data.get("source")),
            order=_as_int(data.get("order"), 0),
        )

    def token_pool(self) -> set[str]:
        """本要点可贡献给所属段落的实义词元集合（主题 + 标题 + 要点）。"""
        pool = content_tokens(self.topic)
        pool |= content_tokens(self.title)
        for bullet in self.bullets:
            pool |= content_tokens(bullet)
        return pool

    def body_token_pool(self) -> set[str]:
        """本要点的「正文侧」实义词元集合（主题 + 要点，**不含标题**）。

        段词表刻意用正文侧词元而非含标题的词表：只有这样，「标题借用别段
        词汇」这种错配才会被归属度比对真实地捕捉到——若标题词元也进入
        本段词表，标题无论写什么都与本段「同源」，错配信号会被抹平。
        """
        pool = content_tokens(self.topic)
        for bullet in self.bullets:
            pool |= content_tokens(bullet)
        return pool


@dataclass
class TalkScript:
    """讲稿要点集合（按要点编号索引）。"""

    entries: dict[str, list[str]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entries": {key: list(value)
                        for key, value in sorted(self.entries.items())},
            "point_total": len(self.entries),
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TalkScript":
        data = _as_mapping(payload)
        raw = _as_mapping(data.get("entries"))
        entries: dict[str, list[str]] = {}
        for key, value in raw.items():
            entries[str(key)] = _as_text_list(value)
        return cls(
            entries=entries,
            notes=_as_text_list(data.get("notes")),
        )

    def for_point(self, point_id: str) -> list[str]:
        """取某要点的讲稿要点；缺失时返回空列表。"""
        return list(self.entries.get(point_id, []))

    def total_lines(self) -> int:
        """讲稿要点总条数。"""
        return sum(len(value) for value in self.entries.values())


@dataclass
class Slide:
    """一张幻灯片（= 一页 = 一个主题）。"""

    slide_id: str = ""
    section: str = SECTION_QUESTION
    topic: str = ""
    title: str = ""
    bullets: list[str] = field(default_factory=list)
    script: list[str] = field(default_factory=list)
    source_point_id: str = ""
    source: str = ""
    index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide_id": self.slide_id,
            "section": self.section,
            "section_label": section_label(self.section),
            "topic": self.topic,
            "title": self.title,
            "bullets": list(self.bullets),
            "bullet_total": len(self.bullets),
            "script": list(self.script),
            "script_lines": len(self.script),
            "source_point_id": self.source_point_id,
            "source": self.source,
            "index": self.index,
            "slide_sha256": sha256_text(self.slide_id + "|" + self.title),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Slide":
        data = _as_mapping(payload)
        return cls(
            slide_id=_as_text(data.get("slide_id")).strip(),
            section=normalize_section(data.get("section")),
            topic=normalize_space(data.get("topic")),
            title=normalize_space(data.get("title")),
            bullets=_as_text_list(data.get("bullets")),
            script=_as_text_list(data.get("script")),
            source_point_id=_as_text(data.get("source_point_id")).strip(),
            source=_as_text(data.get("source")).strip(),
            index=_as_int(data.get("index"), 0),
        )

    def script_text(self) -> str:
        """讲稿全文（用于词数与时长估算）。"""
        return " ".join(self.script)


@dataclass
class AuditFinding:
    """一条结构核对结论（error 级为阻断项）。"""

    code: str = ""
    severity: str = SEVERITY_ERROR
    subject: str = ""
    detail: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "subject": self.subject,
            "detail": self.detail,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuditFinding":
        data = _as_mapping(payload)
        severity = _as_text(data.get("severity")).strip() or SEVERITY_WARNING
        if severity not in (SEVERITY_ERROR, SEVERITY_WARNING):
            severity = SEVERITY_WARNING
        return cls(
            code=_as_text(data.get("code")),
            severity=severity,
            subject=_as_text(data.get("subject")),
            detail=_as_text(data.get("detail")),
            evidence=_as_text(data.get("evidence")),
        )


@dataclass
class PageTiming:
    """一页的时长估算记录。"""

    slide_id: str = ""
    section: str = SECTION_QUESTION
    title: str = ""
    script_units: int = 0
    words_per_minute: int = DEFAULT_WORDS_PER_MINUTE
    minutes: float = 0.0
    cumulative_minutes: float = 0.0
    page_budget_minutes: float = DEFAULT_MINUTES_PER_SLIDE
    within_page_budget: bool = True
    within_total_budget: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide_id": self.slide_id,
            "section": self.section,
            "section_label": section_label(self.section),
            "title": self.title,
            "script_units": int(self.script_units),
            "words_per_minute": int(self.words_per_minute),
            "minutes": _round(self.minutes),
            "cumulative_minutes": _round(self.cumulative_minutes),
            "page_budget_minutes": _round(self.page_budget_minutes),
            "within_page_budget": bool(self.within_page_budget),
            "within_total_budget": bool(self.within_total_budget),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PageTiming":
        data = _as_mapping(payload)
        return cls(
            slide_id=_as_text(data.get("slide_id")),
            section=normalize_section(data.get("section")),
            title=_as_text(data.get("title")),
            script_units=_as_int(data.get("script_units"), 0),
            words_per_minute=_as_int(data.get("words_per_minute"),
                                     DEFAULT_WORDS_PER_MINUTE),
            minutes=_as_float(data.get("minutes"), 0.0),
            cumulative_minutes=_as_float(data.get("cumulative_minutes"), 0.0),
            page_budget_minutes=_as_float(data.get("page_budget_minutes"),
                                          DEFAULT_MINUTES_PER_SLIDE),
            within_page_budget=_as_bool(data.get("within_page_budget"),
                                        default=True),
            within_total_budget=_as_bool(data.get("within_total_budget"),
                                         default=True),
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
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PDFDocument":
        data = _as_mapping(payload)
        offsets = {int(key): int(value) for key, value
                   in _as_mapping(data.get("object_offsets")).items()}
        return cls(
            payload=b"",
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


@dataclass
class DeckBundle:
    """答辩稿核对的完整结果集合（全部由输入与上游产物推出）。"""

    slides: list[Slide] = field(default_factory=list)
    findings: list[AuditFinding] = field(default_factory=list)
    timings: list[PageTiming] = field(default_factory=list)
    constraints: DeckConstraints = field(default_factory=DeckConstraints)
    points: list[ThesisPoint] = field(default_factory=list)
    structure_metrics: dict[str, Any] = field(default_factory=dict)
    topic_metrics: dict[str, Any] = field(default_factory=dict)
    limitation_metrics: dict[str, Any] = field(default_factory=dict)
    timing_metrics: dict[str, Any] = field(default_factory=dict)
    compression_plan: list[dict[str, Any]] = field(default_factory=list)
    upstream: dict[str, Any] = field(default_factory=dict)
    defense_title: str = ""
    presenter: str = ""
    occasion: str = ""
    overall_state: str = STATE_NEEDS_REWORK
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = DATA_ORIGIN_REAL
    fingerprint: str = ""
    human_gate_state: str = HUMAN_AWAITING
    human_confirmed_by: str = ""
    human_confirmed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "slides": [item.to_dict() for item in self.slides],
            "findings": [item.to_dict() for item in self.findings],
            "timings": [item.to_dict() for item in self.timings],
            "constraints": self.constraints.to_dict(),
            "points": [item.to_dict() for item in self.points],
            "structure_metrics": dict(self.structure_metrics),
            "topic_metrics": dict(self.topic_metrics),
            "limitation_metrics": dict(self.limitation_metrics),
            "timing_metrics": dict(self.timing_metrics),
            "compression_plan": [dict(item) for item in self.compression_plan],
            "upstream": dict(self.upstream),
            "defense_title": self.defense_title,
            "presenter": self.presenter,
            "occasion": self.occasion,
            "overall_state": self.overall_state,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "fingerprint": self.fingerprint,
            "human_gate_state": self.human_gate_state,
            "human_confirmed_by": self.human_confirmed_by,
            "human_confirmed_at": self.human_confirmed_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DeckBundle":
        data = _as_mapping(payload)
        return cls(
            slides=[Slide.from_dict(item) for item
                    in _as_sequence(data.get("slides"))],
            findings=[AuditFinding.from_dict(item) for item
                      in _as_sequence(data.get("findings"))],
            timings=[PageTiming.from_dict(item) for item
                     in _as_sequence(data.get("timings"))],
            constraints=DeckConstraints.from_dict(
                _as_mapping(data.get("constraints"))),
            points=[ThesisPoint.from_dict(item) for item
                    in _as_sequence(data.get("points"))],
            structure_metrics=dict(_as_mapping(
                data.get("structure_metrics"))),
            topic_metrics=dict(_as_mapping(data.get("topic_metrics"))),
            limitation_metrics=dict(_as_mapping(
                data.get("limitation_metrics"))),
            timing_metrics=dict(_as_mapping(data.get("timing_metrics"))),
            compression_plan=[dict(item) for item
                              in _as_sequence(data.get("compression_plan"))],
            upstream=dict(_as_mapping(data.get("upstream"))),
            defense_title=_as_text(data.get("defense_title")),
            presenter=_as_text(data.get("presenter")),
            occasion=_as_text(data.get("occasion")),
            overall_state=_as_text(data.get("overall_state"))
            or STATE_NEEDS_REWORK,
            generated_at=_as_text(data.get("generated_at")),
            mode=_as_text(data.get("mode")) or "real",
            data_origin=_as_text(data.get("data_origin"))
            or DATA_ORIGIN_REAL,
            fingerprint=_as_text(data.get("fingerprint")),
            human_gate_state=_as_text(data.get("human_gate_state"))
            or HUMAN_AWAITING,
            human_confirmed_by=_as_text(data.get("human_confirmed_by")),
            human_confirmed_at=_as_text(data.get("human_confirmed_at")),
        )

    def error_findings(self) -> list[AuditFinding]:
        """阻断性问题列表。"""
        return [item for item in self.findings if item.severity == SEVERITY_ERROR]

    def warning_findings(self) -> list[AuditFinding]:
        """提示级问题列表。"""
        return [item for item in self.findings
                if item.severity == SEVERITY_WARNING]

    def slide_by_id(self, slide_id: str) -> Slide | None:
        """按编号取幻灯片；不存在时返回 None。"""
        for slide in self.slides:
            if slide.slide_id == slide_id:
                return slide
        return None


# ---------------------------------------------------------------------------
# 5. 输入解析：把答辩材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_constraints(raw: Any) -> DeckConstraints:
    """解析答辩时长与版面约束；非正数一律抛 ConstraintError。"""
    data = _as_mapping(raw)
    constraints = DeckConstraints.from_dict(data)
    if constraints.total_minutes <= 0:
        raise ConstraintError(
            f"总时长上限必须是正数，收到 {constraints.total_minutes}")
    if constraints.minutes_per_slide <= 0:
        raise ConstraintError(
            f"单页时长上限必须是正数，收到 {constraints.minutes_per_slide}")
    if constraints.words_per_minute <= 0:
        raise ConstraintError(
            f"语速必须是正整数，收到 {constraints.words_per_minute}")
    if constraints.max_slides <= 0:
        raise ConstraintError(
            f"页数上限必须是正整数，收到 {constraints.max_slides}")
    if constraints.max_bullets_per_slide <= 0:
        raise ConstraintError(
            f"单页要点数上限必须是正整数，收到 "
            f"{constraints.max_bullets_per_slide}")
    if constraints.order_mode not in ALLOWED_ORDER_MODES:
        raise ConstraintError(
            f"版面整理方式必须是 {list(ALLOWED_ORDER_MODES)} 之一，"
            f"收到 {constraints.order_mode!r}")
    return constraints


def parse_points(raw: Any) -> list[ThesisPoint]:
    """解析论文要点列表；编号重复、缺标题、缺要点一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise PointStructureError("论文要点列表为空，无法准备答辩 slides")
    points: list[ThesisPoint] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise PointStructureError(
                f"第 {index + 1} 条要点不是对象（收到 {type(item).__name__}）")
        point = ThesisPoint.from_dict(item)
        point.order = index + 1
        if not point.point_id:
            raise PointStructureError(f"第 {index + 1} 条要点缺少 point_id")
        if point.point_id in seen:
            raise PointStructureError(f"要点编号重复：{point.point_id}")
        if not point.section:
            raise PointStructureError(
                f"要点 {point.point_id} 缺少 section（问题/方法/贡献/局限）")
        if not point.topic:
            raise PointStructureError(f"要点 {point.point_id} 缺少 topic")
        if not point.title:
            raise PointStructureError(f"要点 {point.point_id} 缺少 title")
        if not point.bullets:
            raise PointStructureError(
                f"要点 {point.point_id} 没有可上屏的要点")
        seen.add(point.point_id)
        points.append(point)
    return points


def parse_talk_script(raw: Any) -> TalkScript:
    """解析讲稿要点分区。

    接受两种登记形态：``{"entries": {...}, "notes": [...]}``（嵌套）与
    ``{"P1": [...], ...}``（平铺）。任何非字符串/序列的值一律抛错。
    """
    if raw is None:
        return TalkScript()
    if not isinstance(raw, Mapping):
        raise TalkScriptError(
            f"讲稿分区必须是对象，收到 {type(raw).__name__}")
    data = _as_mapping(raw)
    nested = _as_mapping(data.get("entries"))
    source = nested if nested else {
        key: value for key, value in data.items() if key != "notes"}
    entries: dict[str, list[str]] = {}
    for key, value in source.items():
        if not isinstance(value, (str, list, tuple)):
            raise TalkScriptError(
                f"讲稿要点 {key} 必须是字符串或字符串列表，"
                f"收到 {type(value).__name__}")
        entries[str(key)] = _as_line_list(value)
    return TalkScript(
        entries=entries,
        notes=_as_line_list(data.get("notes")),
    )


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型，缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise SlidesSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    points = parse_points(data.get("points"))
    script = parse_talk_script(data.get("talk_script"))
    constraints = parse_constraints(data.get("constraints"))
    defense = _as_mapping(data.get("defense"))
    human = _as_mapping(data.get("human_confirmation"))
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "defense_title": normalize_space(defense.get("title")),
        "presenter": normalize_space(defense.get("presenter")),
        "occasion": normalize_space(defense.get("occasion")),
        "points": points,
        "talk_script": script,
        "constraints": constraints,
        "human_confirmed_by": normalize_space(human.get("confirmed_by")),
        "human_confirmed_at": _as_text(human.get("confirmed_at")).strip(),
        "human_note": normalize_space(human.get("note")),
    }


# ---------------------------------------------------------------------------
# 6. 核心算法零：从论文要点生成幻灯片（版面整理）
# ---------------------------------------------------------------------------


def order_points(points: Sequence[ThesisPoint],
                 order_mode: str = ORDER_AS_LISTED
                 ) -> list[ThesisPoint]:
    """按版面整理方式给要点排序。

    * ``as_listed``：保持作者登记的原始顺序（用于核对作者是否自行分段）；
    * ``by_section``：按「问题 → 方法 → 贡献 → 局限」的规范四段式重排，
      同一段内部保持原顺序；无法识别的段落排在最后并原样保留。
    """
    if order_mode == ORDER_BY_SECTION:
        ordered: list[ThesisPoint] = []
        for section in REQUIRED_SECTIONS:
            ordered.extend(point for point in points
                           if point.section == section)
        ordered.extend(point for point in points
                       if point.section not in REQUIRED_SECTIONS)
        return ordered
    return list(points)


def build_slides(points: Sequence[ThesisPoint],
                 script: TalkScript) -> list[Slide]:
    """把论文要点转成幻灯片：一条要点一页，讲稿要点随页携带。

    「一页一事」在生成阶段即得到保证：一页只承载一条要点的一个主题；
    后续 ``audit_single_topic`` 会用归属度复算独立验证这一点。
    """
    slides: list[Slide] = []
    for index, point in enumerate(points, 1):
        slides.append(Slide(
            slide_id=f"S{index:02d}",
            section=point.section,
            topic=point.topic,
            title=point.title,
            bullets=list(point.bullets),
            script=script.for_point(point.point_id),
            source_point_id=point.point_id,
            source=point.source,
            index=index,
        ))
    return slides


def build_section_vocabularies(points: Sequence[ThesisPoint]
                                ) -> dict[str, set[str]]:
    """为四段分别构造实义词表（用于归属度比对）。

    每段的词表 = 该段全部要点的「主题 + 要点」实义词元的并集（不含标题，
    原因见 ``ThesisPoint.body_token_pool`` 的说明）。
    """
    vocab: dict[str, set[str]] = {section: set()
                                   for section in REQUIRED_SECTIONS}
    for point in points:
        if point.section in vocab:
            vocab[point.section] |= point.body_token_pool()
    return vocab


def build_exclusive_vocabularies(vocab: Mapping[str, set[str]]
                                 ) -> dict[str, set[str]]:
    """把每段词表收缩为「该段独有」的词元。

    一个词元若同时出现在两段及以上的词表里（跨段共性词，例如方法段与
    贡献段都会写到的「数据」），它就无法用来判断一条要点属于哪一段，
    因此被剔除。收缩后剩下的词元具有明确的归属指向，归属度比对因此
    可复算、可复核，且不会因共性词而误判。
    """
    counts: dict[str, int] = {}
    for section in REQUIRED_SECTIONS:
        for token in vocab.get(section, set()):
            counts[token] = counts.get(token, 0) + 1
    exclusive: dict[str, set[str]] = {}
    for section in REQUIRED_SECTIONS:
        exclusive[section] = {token for token in vocab.get(section, set())
                              if counts.get(token, 0) == 1}
    return exclusive


def attribute_text(text: Any, vocab: Mapping[str, set[str]]
                   ) -> tuple[str, float, dict[str, float]]:
    """把一段文本归属到最匹配的段落。

    返回 ``(归属段落, 归属覆盖度, 各段覆盖度明细)``。覆盖度定义为
    「该文本实义词元中出现在某段（独有）词表内的比例」；全部覆盖度均低于
    可靠阈值时归属段落为空串（不可判定），此时不据此下任何结论。
    """
    tokens = content_tokens(text)
    scores: dict[str, float] = {}
    for section in REQUIRED_SECTIONS:
        scores[section] = _round(token_coverage(tokens, vocab.get(section,
                                                                    set())))
    if not tokens:
        return "", 0.0, scores
    best_section = ""
    best_score = 0.0
    for section in REQUIRED_SECTIONS:
        if scores[section] > best_score + 1e-12:
            best_section = section
            best_score = scores[section]
    if best_score < ATTRIBUTION_RELIABLE:
        return "", best_score, scores
    return best_section, best_score, scores


def foreign_containment(text: Any, point_pools: Mapping[str, set[str]],
                        own_point_id: str) -> tuple[str, float]:
    """检测一条文本是否「几乎完整地」来自另一个要点。

    返回 ``(外来要点编号, 包含度)``。包含度 = 该文本实义词元中被某个
    **别的**要点词池覆盖的比例；归属到自己要点时不算外来。
    这条信号用来识别「把别页的内容搬到本页」这种硬性混页。
    """
    tokens = content_tokens(text)
    if not tokens:
        return "", 0.0
    best_id = ""
    best_score = 0.0
    for point_id, pool in point_pools.items():
        if point_id == own_point_id:
            continue
        score = token_coverage(tokens, pool)
        if score > best_score + 1e-12:
            best_id = point_id
            best_score = score
    return best_id, _round(best_score)


# ---------------------------------------------------------------------------
# 7. 核心算法一：四段式结构核对
# ---------------------------------------------------------------------------


def audit_structure(slides: Sequence[Slide],
                    points: Sequence[ThesisPoint]) -> tuple[list[AuditFinding],
                                                            dict[str, Any]]:
    """核对「结构四段式」：四段齐全、顺序正确、每段在版面上连续。

    * 缺段（问题/方法/贡献/局限 任一未出现）→ 阻断；
    * 顺序错（首次出现的段落序列不等于规范四段序列）→ 阻断；
    * 段落被别段打断（同一段出现在不相邻的两段之间）→ 阻断；
    * 出现规范之外的段落名 → 阻断（无法归入四段式）。
    """
    findings: list[AuditFinding] = []
    if not slides:
        findings.append(AuditFinding(
            code=CODE_MISSING_SECTION,
            severity=SEVERITY_ERROR,
            subject="deck",
            detail="答辩稿没有任何页面，无法核对四段式结构",
            evidence=ARTIFACT_STRUCT_CSV))
        return findings, {"slide_total": 0, "section_order": [],
                          "missing_sections": list(REQUIRED_SECTIONS)}

    present = [slide.section for slide in slides]
    first_occurrence: list[str] = []
    for section in present:
        if section not in first_occurrence:
            first_occurrence.append(section)

    unknown = [section for section in first_occurrence
               if section not in REQUIRED_SECTIONS]
    for section in unknown:
        findings.append(AuditFinding(
            code=CODE_UNKNOWN_SECTION,
            severity=SEVERITY_ERROR,
            subject=section,
            detail=(f"页面使用了规范四段之外的段落「{section}」，"
                    "答辩稿只允许问题、方法、贡献、局限四段"),
            evidence=ARTIFACT_STRUCT_CSV))

    missing = [section for section in REQUIRED_SECTIONS
               if section not in first_occurrence]
    for section in missing:
        findings.append(AuditFinding(
            code=CODE_MISSING_SECTION,
            severity=SEVERITY_ERROR,
            subject=section,
            detail=(f"四段式结构缺少「{section_label(section)}」段："
                    "答辩稿必须同时覆盖问题、方法、贡献、局限"),
            evidence=ARTIFACT_STRUCT_CSV))

    expected = [section for section in REQUIRED_SECTIONS
                if section in first_occurrence]
    if not missing and first_occurrence != expected:
        findings.append(AuditFinding(
            code=CODE_SECTION_ORDER_INVALID,
            severity=SEVERITY_ERROR,
            subject="deck",
            detail=(f"四段顺序为 {'→'.join(first_occurrence)}，"
                    f"规范顺序应为 {'→'.join(expected)}"),
            evidence=ARTIFACT_STRUCT_CSV))

    # 段落连续性：同一段的页面必须相邻（不允许被别段打断）。
    runs: dict[str, list[int]] = {}
    for index, section in enumerate(present):
        runs.setdefault(section, []).append(index)
    for section, indexes in sorted(runs.items()):
        span = indexes[-1] - indexes[0] + 1
        if span > len(indexes):
            interrupted = [present[pos] for pos in range(indexes[0], span)
                           if present[pos] != section]
            findings.append(AuditFinding(
                code=CODE_SECTION_INTERLEAVED,
                severity=SEVERITY_ERROR,
                subject=section,
                detail=(f"「{section_label(section)}」段的页面被 "
                        f"{'、'.join(sorted(set(interrupted)))} 打断，"
                        "四段必须各自连续呈现"),
                evidence=ARTIFACT_STRUCT_CSV))

    section_page_counts = {section: sum(1 for item in present
                                         if item == section)
                            for section in REQUIRED_SECTIONS}
    metrics = {
        "slide_total": len(slides),
        "point_total": len(points),
        "section_order": list(first_occurrence),
        "expected_order": list(expected),
        "missing_sections": list(missing),
        "unknown_sections": list(unknown),
        "section_page_counts": section_page_counts,
        "section_present_total": sum(1 for section in REQUIRED_SECTIONS
                                     if section in first_occurrence),
        "order_valid": not missing and first_occurrence == expected,
        "contiguous": not any(item.code == CODE_SECTION_INTERLEAVED
                              for item in findings),
    }
    return findings, metrics


# ---------------------------------------------------------------------------
# 8. 核心算法二：一页一事核对（归属度比对）
# ---------------------------------------------------------------------------


def audit_single_topic(slides: Sequence[Slide],
                       vocab: Mapping[str, set[str]],
                       point_pools: Mapping[str, set[str]],
                       constraints: DeckConstraints
                       ) -> tuple[list[AuditFinding], dict[str, Any]]:
    """核对「一页一事」。

    判定方式（两条独立信号，任一命中即判该页混入第二个主题）：

        1. **归属度比对**：把该页每条要点分别与四段的「独有词表」求覆盖度，
           若某条要点归属到别段的覆盖度达到阈值且比本页所属段高出归属边界，
           即判该页混入两个主题；
        2. **外来内容比对**：若某条要点被**另一个要点**的词池几乎完整包含
           （覆盖度不低于 ``FOREIGN_CONTAINMENT_MIN``），说明它是把别页的
           内容搬到了本页，同样判为混页。

    另外：

        * 页面要点数超过单页上限 → 阻断（一页塞太多事）；
        * 页面既无标题也无要点 → 阻断（空页）；
        * 页面标题归属到别段 → 阻断（标题与正文不是一件事）；
        * 两页主题几乎重复 → 提示（同一件事讲两遍）。

    以上判定全部由输入材料的词表与文本复算，不依赖任何预设结论。
    """
    findings: list[AuditFinding] = []
    page_topics: dict[str, list[dict[str, Any]]] = {}
    for slide in slides:
        details: list[dict[str, Any]] = []
        for bullet in slide.bullets:
            attributed, score, _scores = attribute_text(bullet, vocab)
            own_score = _round(token_coverage(
                content_tokens(bullet), vocab.get(slide.section, set())))
            foreign_id, foreign_score = foreign_containment(
                bullet, point_pools, slide.source_point_id)
            entry = {
                "section": attributed,
                "coverage": _round(score),
                "own_coverage": own_score,
                "foreign_point_id": foreign_id,
                "foreign_coverage": foreign_score,
                "bullet": bullet,
            }
            details.append(entry)
            if attributed and attributed != slide.section \
                    and score >= ATTRIBUTION_MIN_COVERAGE \
                    and score - own_score >= ATTRIBUTION_MARGIN:
                findings.append(AuditFinding(
                    code=CODE_MIXED_TOPIC_PAGE,
                    severity=SEVERITY_ERROR,
                    subject=slide.slide_id,
                    detail=(f"页面 {slide.slide_id} 的要点"
                            f"「{normalize_space(bullet)[:60]}」"
                            f"归属到「{section_label(attributed)}」段"
                            f"（覆盖度 {score:.4f}，本页所属段 "
                            f"{own_score:.4f}），一页只应承载一个主题"),
                    evidence=ARTIFACT_STRUCT_CSV))
            if foreign_id and foreign_score >= FOREIGN_CONTAINMENT_MIN:
                findings.append(AuditFinding(
                    code=CODE_MIXED_TOPIC_PAGE,
                    severity=SEVERITY_ERROR,
                    subject=slide.slide_id,
                    detail=(f"页面 {slide.slide_id} 的要点"
                            f"「{normalize_space(bullet)[:60]}」几乎完整来自"
                            f"要点 {foreign_id}（包含度 {foreign_score:.4f}），"
                            "属于把别页内容搬到了本页"),
                    evidence=ARTIFACT_STRUCT_CSV))
        page_topics[slide.slide_id] = details

        if len(slide.bullets) > constraints.max_bullets_per_slide:
            findings.append(AuditFinding(
                code=CODE_PAGE_OVERLOADED,
                severity=SEVERITY_ERROR,
                subject=slide.slide_id,
                detail=(f"页面 {slide.slide_id} 有 {len(slide.bullets)} 条要点，"
                        f"超过单页上限 {constraints.max_bullets_per_slide} 条，"
                        "一页一事要求拆页"),
                evidence=ARTIFACT_STRUCT_CSV))

        if not slide.title and not slide.bullets:
            findings.append(AuditFinding(
                code=CODE_EMPTY_PAGE,
                severity=SEVERITY_ERROR,
                subject=slide.slide_id,
                detail=f"页面 {slide.slide_id} 既没有标题也没有要点",
                evidence=ARTIFACT_STRUCT_CSV))

        title_attributed, title_score, _title_scores = attribute_text(
            slide.title, vocab)
        if title_attributed and title_attributed != slide.section \
                and title_score >= ATTRIBUTION_MIN_COVERAGE:
            findings.append(AuditFinding(
                code=CODE_TITLE_SECTION_MISMATCH,
                severity=SEVERITY_ERROR,
                subject=slide.slide_id,
                detail=(f"页面 {slide.slide_id} 的标题「"
                        f"{normalize_space(slide.title)[:60]}」归属到"
                        f"「{section_label(title_attributed)}」段"
                        f"（覆盖度 {title_score:.4f}），标题与页面内容不是"
                        "同一件事"),
                evidence=ARTIFACT_STRUCT_CSV))

    # 主题重复检测：同一段内两页主题高度相似。
    for i in range(len(slides)):
        for j in range(i + 1, len(slides)):
            left, right = slides[i], slides[j]
            if left.section != right.section:
                continue
            similarity = shingle_similarity(left.topic, right.topic)
            if similarity >= 0.85:
                findings.append(AuditFinding(
                    code=CODE_DUPLICATE_TOPIC_PAGE,
                    severity=SEVERITY_WARNING,
                    subject=left.slide_id,
                    detail=(f"页面 {left.slide_id} 与 {right.slide_id} 的主题"
                            f"相似度 {similarity:.4f}，同一件事讲了两遍"),
                    evidence=ARTIFACT_STRUCT_CSV))

    mixed_pages = sorted({item.subject for item in findings
                           if item.code == CODE_MIXED_TOPIC_PAGE})
    metrics = {
        "slide_total": len(slides),
        "max_bullets_per_slide": constraints.max_bullets_per_slide,
        "max_bullet_observed": max((len(slide.bullets) for slide in slides),
                                    default=0),
        "mixed_topic_page_total": len(mixed_pages),
        "mixed_topic_pages": mixed_pages,
        "overloaded_page_total": sum(1 for item in findings
                                     if item.code == CODE_PAGE_OVERLOADED),
        "attribution_min_coverage": ATTRIBUTION_MIN_COVERAGE,
        "attribution_margin": ATTRIBUTION_MARGIN,
        "attribution_reliable": ATTRIBUTION_RELIABLE,
        "foreign_containment_min": FOREIGN_CONTAINMENT_MIN,
        "page_topic_map": {slide_id: list(details)
                           for slide_id, details in page_topics.items()},
    }
    return findings, metrics


# ---------------------------------------------------------------------------
# 9. 核心算法三：局限单独成页核对
# ---------------------------------------------------------------------------


def audit_limitation_isolated(slides: Sequence[Slide],
                              vocab: Mapping[str, set[str]],
                              point_pools: Mapping[str, set[str]]
                              ) -> tuple[list[AuditFinding], dict[str, Any]]:
    """核对「局限单独成页」。

    四条独立判定：
        1. 必须至少存在一页专讲局限（否则阻断）；
        2. 局限页不得夹带他段内容：他段归属的要点出现在局限页 → 阻断；
        3. 他页不得夹带局限内容：归属到局限段的要点出现在别页 → 阻断；
        4. 局限页不得被别页拆散：局限页序号必须连续 → 阻断。

    「夹带」的识别用与「一页一事」相同的两条信号：独有词表归属度 + 外来
    要点包含度，因此两处判定口径一致、可交叉复核。
    """
    findings: list[AuditFinding] = []
    limitation_indexes = [index for index, slide in enumerate(slides)
                          if slide.section == SECTION_LIMITATION]
    if not limitation_indexes:
        findings.append(AuditFinding(
            code=CODE_LIMITATION_PAGE_MISSING,
            severity=SEVERITY_ERROR,
            subject="deck",
            detail="答辩稿没有单独讲局限的页面，局限必须单独成页",
            evidence=ARTIFACT_STRUCT_CSV))

    if limitation_indexes:
        span = limitation_indexes[-1] - limitation_indexes[0] + 1
        if span != len(limitation_indexes):
            findings.append(AuditFinding(
                code=CODE_LIMITATION_SPLIT,
                severity=SEVERITY_ERROR,
                subject=slides[limitation_indexes[0]].slide_id,
                detail=(f"局限页出现在第 {limitation_indexes[0] + 1} 至第 "
                        f"{limitation_indexes[-1] + 1} 页之间但并不连续，"
                        "局限内容应集中在一段连续页面上"),
                evidence=ARTIFACT_STRUCT_CSV))

    limitation_ids = {slides[index].slide_id for index in limitation_indexes}
    for slide in slides:
        for bullet in slide.bullets:
            attributed, score, _scores = attribute_text(bullet, vocab)
            foreign_id, foreign_score = foreign_containment(
                bullet, point_pools, slide.source_point_id)
            if attributed == SECTION_LIMITATION \
                    and slide.section != SECTION_LIMITATION \
                    and score >= ATTRIBUTION_MIN_COVERAGE:
                findings.append(AuditFinding(
                    code=CODE_LIMITATION_MIXED,
                    severity=SEVERITY_ERROR,
                    subject=slide.slide_id,
                    detail=(f"页面 {slide.slide_id} 属于"
                            f"「{section_label(slide.section)}」段，却包含"
                            f"归属到「局限」的要点"
                            f"（覆盖度 {score:.4f}）：局限只能单独成页"),
                    evidence=ARTIFACT_STRUCT_CSV))
            if attributed and attributed != SECTION_LIMITATION \
                    and slide.section == SECTION_LIMITATION \
                    and score >= ATTRIBUTION_MIN_COVERAGE:
                findings.append(AuditFinding(
                    code=CODE_LIMITATION_MIXED,
                    severity=SEVERITY_ERROR,
                    subject=slide.slide_id,
                    detail=(f"局限页 {slide.slide_id} 混入了归属到"
                            f"「{section_label(attributed)}」的要点"
                            f"（覆盖度 {score:.4f}）：局限页只讲局限"),
                    evidence=ARTIFACT_STRUCT_CSV))
            if foreign_id and foreign_score >= FOREIGN_CONTAINMENT_MIN:
                foreign_section = ""
                for slide_ref in slides:
                    if slide_ref.source_point_id == foreign_id:
                        foreign_section = slide_ref.section
                        break
                if foreign_section == SECTION_LIMITATION \
                        and slide.section != SECTION_LIMITATION:
                    findings.append(AuditFinding(
                        code=CODE_LIMITATION_MIXED,
                        severity=SEVERITY_ERROR,
                        subject=slide.slide_id,
                        detail=(f"页面 {slide.slide_id} 包含了来自局限要点 "
                                f"{foreign_id} 的内容（包含度 "
                                f"{foreign_score:.4f}）：局限只能单独成页"),
                        evidence=ARTIFACT_STRUCT_CSV))

    metrics = {
        "limitation_page_total": len(limitation_indexes),
        "limitation_pages": sorted(limitation_ids),
        "limitation_page_indexes": [index + 1 for index in
                                     limitation_indexes],
        "limitation_contiguous": bool(limitation_indexes) and (
            limitation_indexes[-1] - limitation_indexes[0] + 1
            == len(limitation_indexes)),
        "mixed_total": sum(1 for item in findings
                           if item.code == CODE_LIMITATION_MIXED),
    }
    return findings, metrics


# ---------------------------------------------------------------------------
# 10. 核心算法四：时长可控核对与压缩方案
# ---------------------------------------------------------------------------


def build_timings(slides: Sequence[Slide],
                   constraints: DeckConstraints
                   ) -> tuple[list[PageTiming], dict[str, Any]]:
    """按讲稿词数 ÷ 语速逐页估算用时，并累计。

    估算口径完全公开：语速单位数 = 汉字个数 + 英文单词个数；
    页用时 = 语速单位数 ÷ 语速（词/分）。
    """
    timings: list[PageTiming] = []
    cumulative = 0.0
    for slide in slides:
        units = count_speech_units(slide.script_text())
        minutes = estimate_minutes(units, constraints.words_per_minute)
        cumulative += minutes
        timings.append(PageTiming(
            slide_id=slide.slide_id,
            section=slide.section,
            title=slide.title,
            script_units=units,
            words_per_minute=constraints.words_per_minute,
            minutes=minutes,
            cumulative_minutes=_round(cumulative),
            page_budget_minutes=_round(constraints.minutes_per_slide),
            within_page_budget=(minutes <= constraints.minutes_per_slide
                                + TIME_EPSILON),
            within_total_budget=(cumulative <= constraints.total_minutes
                                 + TIME_EPSILON),
        ))
    minutes_list = [item.minutes for item in timings]
    metrics = {
        "slide_total": len(timings),
        "total_script_units": sum(item.script_units for item in timings),
        "estimated_total_minutes": _round(sum(minutes_list)),
        "total_budget_minutes": _round(constraints.total_minutes),
        "page_budget_minutes": _round(constraints.minutes_per_slide),
        "words_per_minute": int(constraints.words_per_minute),
        "over_page_total": sum(1 for item in timings
                               if not item.within_page_budget),
        "over_total": (sum(minutes_list)
                       > constraints.total_minutes + TIME_EPSILON),
        "max_page_minutes": _round(max(minutes_list, default=0.0)),
        "mean_page_minutes": _round(_mean(minutes_list)),
        "median_page_minutes": _round(_percentile(sorted(minutes_list), 0.5)),
        "min_page_minutes": _round(min(minutes_list, default=0.0)),
        "page_minutes_std": _round(_sample_std(minutes_list)),
        "buffer_minutes": _round(constraints.total_minutes
                                  - sum(minutes_list)),
    }
    return timings, metrics


def plan_compression(timings: Sequence[PageTiming],
                     constraints: DeckConstraints) -> list[dict[str, Any]]:
    """给出「需要压缩的页」清单（可复算的贪心算法）。

    步骤：
        1. 算出总缺口 = 估算总用时 − 总时长上限（<= 0 时无需压缩）；
        2. 把各页按「超出单页上限的分钟数」降序排列（同值按页号升序，
           保证结果确定）；
        3. 依次从这些页里按缺口需要裁掉多少分钟就裁多少分钟，累计到补齐缺口
           为止，输出每页的裁剪量与节省分钟数。
    """
    total_minutes = sum(item.minutes for item in timings)
    deficit = total_minutes - constraints.total_minutes
    if deficit <= TIME_EPSILON or not timings:
        return []
    ordered = sorted(
        timings,
        key=lambda item: (-max(0.0, item.minutes - item.page_budget_minutes),
                          item.slide_id))
    remaining = deficit
    plan: list[dict[str, Any]] = []
    for timing in ordered:
        if remaining <= TIME_EPSILON:
            break
        excess = max(0.0, timing.minutes - timing.page_budget_minutes)
        if excess <= TIME_EPSILON:
            continue
        take = min(excess, remaining)
        units_to_cut = int(math.ceil(take * constraints.words_per_minute))
        plan.append({
            "slide_id": timing.slide_id,
            "section": timing.section,
            "title": timing.title,
            "minutes_to_cut": _round(take),
            "units_to_cut": units_to_cut,
            "saved_minutes": _round(take),
        })
        remaining -= take
    return plan


def audit_timing(slides: Sequence[Slide], timings: Sequence[PageTiming],
                 constraints: DeckConstraints
                 ) -> tuple[list[AuditFinding], dict[str, Any], list[dict[str, Any]]]:
    """核对「时长可控」：逐页上限、总时长上限、页数上限、讲稿缺失。"""
    findings: list[AuditFinding] = []
    total_minutes = sum(item.minutes for item in timings)

    for slide in slides:
        if not slide.script:
            findings.append(AuditFinding(
                code=CODE_SPEECH_SCRIPT_MISSING,
                severity=SEVERITY_ERROR,
                subject=slide.slide_id,
                detail=(f"页面 {slide.slide_id} 没有讲稿要点，"
                        "无法估算该页用时，也无法据此准备答辩"),
                evidence=ARTIFACT_TIMING_CSV))

    for timing in timings:
        if not timing.within_page_budget:
            findings.append(AuditFinding(
                code=CODE_PAGE_TIME_EXCEEDED,
                severity=SEVERITY_ERROR,
                subject=timing.slide_id,
                detail=(f"页面 {timing.slide_id} 估算用时 "
                        f"{timing.minutes:.4f} 分钟，超过单页上限 "
                        f"{constraints.minutes_per_slide:.4f} 分钟"),
                evidence=ARTIFACT_TIMING_CSV))

    compression: list[dict[str, Any]] = []
    if total_minutes > constraints.total_minutes + TIME_EPSILON:
        compression = plan_compression(timings, constraints)
        targets = "、".join(item["slide_id"] for item in compression) or "（无）"
        findings.append(AuditFinding(
            code=CODE_TOTAL_TIME_EXCEEDED,
            severity=SEVERITY_ERROR,
            subject="deck",
            detail=(f"估算总用时 {total_minutes:.4f} 分钟，超过总时长上限 "
                    f"{constraints.total_minutes:.4f} 分钟，"
                    f"缺口 {total_minutes - constraints.total_minutes:.4f} "
                    f"分钟；需要压缩的页：{targets}"),
            evidence=ARTIFACT_TIMING_CSV))

    if len(slides) > constraints.max_slides:
        findings.append(AuditFinding(
            code=CODE_SLIDE_COUNT_EXCEEDED,
            severity=SEVERITY_ERROR,
            subject="deck",
            detail=(f"答辩稿共 {len(slides)} 页，超过页数上限 "
                    f"{constraints.max_slides} 页"),
            evidence=ARTIFACT_TIMING_CSV))

    metrics = {
        "slide_total": len(slides),
        "estimated_total_minutes": _round(total_minutes),
        "total_budget_minutes": _round(constraints.total_minutes),
        "page_budget_minutes": _round(constraints.minutes_per_slide),
        "words_per_minute": int(constraints.words_per_minute),
        "deficit_minutes": _round(max(0.0, total_minutes
                                       - constraints.total_minutes)),
        "compression_page_total": len(compression),
        "compression_pages": [item["slide_id"] for item in compression],
        "over_page_total": sum(1 for item in timings
                               if not item.within_page_budget),
        "within_budget": (total_minutes <= constraints.total_minutes
                          + TIME_EPSILON),
        "max_slides": int(constraints.max_slides),
    }
    return findings, metrics, compression


# ---------------------------------------------------------------------------
# 11. 纯标准库 PDF 1.4 写入器（一张幻灯片 = 一个 PDF 页面）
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
        if piece.strip() == "":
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
        if len(token) > width:
            if current:
                lines.append(current)
                current = ""
            lines.extend(_split_oversized(token, width))
            continue
        if not current:
            current = token
        elif len(current) + 1 + len(token) <= width:
            current = current + " " + token
        else:
            lines.append(current)
            current = token
    if current:
        lines.append(current)
    return lines


def _split_oversized(token: str, width: int) -> list[str]:
    """把超长 token 按字符切开，但不切开 ``[U+XXXX]`` 标记。"""
    pieces: list[str] = []
    current = ""
    index = 0
    while index < len(token):
        match = ASCII_MARKER_RE.match(token, index)
        if match:
            atom = match.group(0)
            if len(current) + len(atom) > width and current:
                pieces.append(current)
                current = ""
            current += atom
            index = match.end()
            continue
        atom = token[index]
        if len(current) + 1 > width and current:
            pieces.append(current)
            current = ""
        current += atom
        index += 1
    if current:
        pieces.append(current)
    return pieces or [""]


def wrap_for_pdf(value: Any, width: int = PDF_LINE_WIDTH) -> list[str]:
    """按 PDF 安全字符宽度把一行折成多行。"""
    return split_pdf_line(value, width)


def pdf_line_style(line: str) -> tuple[str, int, str]:
    """按行首标记决定字体与字号；返回 (字体名, 字号, 正文)。"""
    if line.startswith("## "):
        return "F2", PDF_TITLE_FONT_SIZE, line[3:]
    if line.startswith("# "):
        return "F2", PDF_TITLE_FONT_SIZE, line[2:]
    if line.startswith("> "):
        return "F1", PDF_META_FONT_SIZE, line[2:]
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


def build_slides_pdf(pages: Sequence[Sequence[str]], *,
                     title: str,
                     author: str,
                     creation_date: str = "",
                     line_width: int = PDF_LINE_WIDTH,
                     font_size: int = PDF_FONT_SIZE,
                     leading: int = PDF_LEADING,
                     margin_left: int = PDF_MARGIN_LEFT,
                     top_y: int = PDF_TOP_Y) -> PDFDocument:
    """从「每页的行序列」生成 PDF：**一个 PDF 页面 = 一张幻灯片**。

    对象编号：1=Catalog，2=Pages，3=Font(F1)，4=Font(F2)，5=Info，
    之后每页占两个对象（Page + Contents）。页数由 ``pages`` 的长度决定，
    因此 PDF 页数恒等于幻灯片张数（自测中直接断言这一点）。
    """
    if not pages:
        raise PDFBuildError("幻灯片页列表为空，拒绝生成空壳 PDF")
    catalog_id, pages_id = 1, 2
    font_id, bold_font_id, info_id = 3, 4, 5
    page_count = len(pages)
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
        physical: list[str] = []
        for logical in pages[index]:
            physical.extend(wrap_for_pdf(logical, line_width))
        stream = build_content_stream(
            physical, font_size=font_size, leading=leading,
            margin_left=margin_left, top_y=top_y)
        bodies[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream + b"\nendstream"
        )
    bodies[info_id] = (
        f"<< /Title ({pdf_escape(ascii_transliterate(title))}) "
        f"/Author ({pdf_escape(ascii_transliterate(author))}) "
        f"/Producer ({pdf_escape(ascii_transliterate(PDF_PRODUCER))}) "
        f"/Creator (Step098-DefenseSlides) "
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
        "validation": dict(validation),
        "statement": (
            "PDF 由纯标准库装配：Catalog/Pages/Page/Contents/Font(Helvetica) "
            "对象齐备，一个 PDF 页面对应一张幻灯片，xref 偏移按写入前字节长度"
            "精确计算，可由 validate_pdf_bytes 独立复算；非 ASCII 正文以可逆 "
            "[U+XXXX] 转写进内容流，完整中文全文见同名 .md。"),
    }


# ---------------------------------------------------------------------------
# 12. 整合计算：把四组判定装配成一个可复算的结果集合
# ---------------------------------------------------------------------------


def build_deck_bundle(parsed: Mapping[str, Any], *,
                      upstream: Mapping[str, Any] | None = None,
                      config: Mapping[str, Any] | None = None,
                      generated_at: str = "",
                      mode: str = "real",
                      data_origin: str = DATA_ORIGIN_REAL
                      ) -> DeckBundle:
    """执行答辩稿核对，返回结构化结果（纯函数：不写文件、不依赖外部状态）。"""
    settings = dict(config or {})
    constraints = parsed["constraints"]
    constraints = DeckConstraints(
        total_minutes=_as_float(
            settings.get("defense_total_minutes"),
            constraints.total_minutes),
        minutes_per_slide=_as_float(
            settings.get("defense_minutes_per_slide"),
            constraints.minutes_per_slide),
        words_per_minute=_as_int(
            settings.get("defense_words_per_minute"),
            constraints.words_per_minute),
        max_slides=_as_int(
            settings.get("defense_max_slides"), constraints.max_slides),
        max_bullets_per_slide=_as_int(
            settings.get("defense_max_bullets_per_slide"),
            constraints.max_bullets_per_slide),
        order_mode=_as_text(
            settings.get("defense_order_mode")) or constraints.order_mode,
    )
    if constraints.words_per_minute <= 0:
        raise ConstraintError(
            f"语速必须是正整数，收到 {constraints.words_per_minute}")
    if constraints.total_minutes <= 0:
        raise ConstraintError(
            f"总时长上限必须是正数，收到 {constraints.total_minutes}")

    points: list[ThesisPoint] = list(parsed["points"])
    ordered = order_points(points, constraints.order_mode)
    slides = build_slides(ordered, parsed["talk_script"])

    section_vocab = build_section_vocabularies(points)
    exclusive_vocab = build_exclusive_vocabularies(section_vocab)
    point_pools = {point.point_id: point.token_pool() for point in points}

    structure_findings, structure_metrics = audit_structure(slides, points)
    topic_findings, topic_metrics = audit_single_topic(
        slides, exclusive_vocab, point_pools, constraints)
    limitation_findings, limitation_metrics = audit_limitation_isolated(
        slides, exclusive_vocab, point_pools)
    timings, timing_metrics = build_timings(slides, constraints)
    timing_findings, duration_metrics, compression = audit_timing(
        slides, timings, constraints)

    findings: list[AuditFinding] = []
    findings.extend(structure_findings)
    findings.extend(topic_findings)
    findings.extend(limitation_findings)
    findings.extend(timing_findings)

    upstream_info = dict(upstream or {})
    if not _as_bool(upstream_info.get("available"), default=False):
        findings.append(AuditFinding(
            code=CODE_UPSTREAM_UNAVAILABLE,
            severity=SEVERITY_WARNING,
            subject=f"upstream_{UPSTREAM_STEP:03d}",
            detail=(f"上游 {UPSTREAM_STEP:03d} 学位论文整合稿不可用："
                    f"{_as_text(upstream_info.get('reason')) or '未登记原因'}"
                    "；本次未据此推断任何论文内容"),
            evidence=ARTIFACT_JSON))

    human_by = _as_text(parsed.get("human_confirmed_by"))
    human_at = _as_text(parsed.get("human_confirmed_at"))
    gate = HUMAN_CONFIRMED if (human_by and human_at) else HUMAN_AWAITING

    bundle = DeckBundle(
        slides=slides,
        findings=findings,
        timings=timings,
        constraints=constraints,
        points=points,
        structure_metrics=structure_metrics,
        topic_metrics=topic_metrics,
        limitation_metrics=limitation_metrics,
        timing_metrics={**timing_metrics, **duration_metrics},
        compression_plan=compression,
        upstream=upstream_info,
        defense_title=_as_text(parsed.get("defense_title")),
        presenter=_as_text(parsed.get("presenter")),
        occasion=_as_text(parsed.get("occasion")),
        generated_at=generated_at or utc_now_iso(),
        mode=mode,
        data_origin=data_origin,
        human_gate_state=gate,
        human_confirmed_by=human_by,
        human_confirmed_at=human_at,
    )
    bundle.overall_state = (STATE_READY if not bundle.error_findings()
                            else STATE_NEEDS_REWORK)
    bundle.fingerprint = sha256_obj({
        "slides": [item.to_dict() for item in slides],
        "findings": [item.to_dict() for item in findings],
        "timings": [item.to_dict() for item in timings],
        "constraints": constraints.to_dict(),
        "structure_metrics": structure_metrics,
        "topic_metrics": topic_metrics,
        "limitation_metrics": limitation_metrics,
        "timing_metrics": bundle.timing_metrics,
        "compression_plan": compression,
        "overall_state": bundle.overall_state,
    })
    return bundle


# ---------------------------------------------------------------------------
# 13. 产物渲染：逐页讲稿全文（Markdown）与 PDF 页面行
# ---------------------------------------------------------------------------


def slides_pdf_pages(bundle: DeckBundle) -> list[list[str]]:
    """生成 PDF 的逐页逻辑行：**一页 = 一张幻灯片**，页数即幻灯片张数。

    每页包含：页码与所属段、标题、上屏要点、讲稿首行提示与该页用时。
    讲稿全文放在同名 ``.md`` 中（PDF 页面空间有限，且中文无法用 Helvetica
    呈现），两者同源、逐页对应。
    """
    total = len(bundle.slides)
    pages: list[list[str]] = []
    for slide in bundle.slides:
        timing = None
        for item in bundle.timings:
            if item.slide_id == slide.slide_id:
                timing = item
                break
        minutes = timing.minutes if timing is not None else 0.0
        cumulative = timing.cumulative_minutes if timing is not None else 0.0
        lines: list[str] = []
        lines.append(
            f"## SLIDE {slide.index}/{total} | "
            f"SECTION: {slide.section.upper()} | {slide.slide_id}")
        lines.append(f"> Section label: {section_label(slide.section)}")
        lines.append(f"# {slide.title}")
        lines.append(f"> Topic: {slide.topic}")
        lines.append("")
        for bullet in slide.bullets:
            lines.append(f"  - {bullet}")
        lines.append("")
        script_preview = " / ".join(slide.script[:2])
        if script_preview:
            lines.append(f"> Script: {script_preview}")
        lines.append(
            f"> Time: {minutes:.2f} min | cumulative {cumulative:.2f} / "
            f"{bundle.constraints.total_minutes:.2f} min")
        pages.append(lines)
    return pages


def render_script_markdown(bundle: DeckBundle) -> str:
    """渲染逐页讲稿全文（与 PDF 同源，便于人工逐页复核）。"""
    lines: list[str] = []
    lines.append("# 098 答辩 slides 讲稿（Defense Slide Script）")
    lines.append("")
    lines.append(f"> 题目：{bundle.defense_title or '未登记'}")
    lines.append(f"> 报告人：{bundle.presenter or '未登记'}")
    lines.append(f"> 场合：{bundle.occasion or '未登记'}")
    lines.append(f"> 生成时间（UTC）：{bundle.generated_at}")
    lines.append(f"> 数据来源：{bundle.data_origin}；运行模式：{bundle.mode}")
    lines.append(f"> 总体状态：{bundle.overall_state}")
    lines.append(f"> 指纹（SHA-256）：{bundle.fingerprint}")
    lines.append(f"> 幻灯片张数：{len(bundle.slides)}")
    lines.append(f"> 估算总用时："
                 f"{bundle.timing_metrics.get('estimated_total_minutes')} 分钟"
                 f"（上限 {bundle.constraints.total_minutes} 分钟）")
    lines.append("")
    lines.append("## 0. 核对声明与边界")
    lines.append("")
    lines.append(f"- 结构标记：`{STRUCTURE_TAG}`")
    lines.append(f"- 一页一事标记：`{ONE_TOPIC_TAG}`")
    lines.append(f"- 局限单独成页标记：`{LIMITATION_TAG}`")
    lines.append(f"- 时长标记：`{TIMING_TAG}`")
    lines.append(f"- {SCOPE_STATEMENT}")
    lines.append(f"- {UPSTREAM_STATEMENT}")
    if bundle.data_origin == DATA_ORIGIN_SELFTEST:
        lines.append(f"- {SYNTHETIC_STATEMENT}")
    lines.append("")
    lines.append("## 1. 四段式结构总览")
    lines.append("")
    lines.append(io.markdown_table(
        ["段落", "页数", "页号"],
        [[section_label(section),
          bundle.structure_metrics.get("section_page_counts", {}).get(
              section, 0),
          "、".join(str(slide.index) for slide in bundle.slides
                    if slide.section == section) or "无"]
         for section in REQUIRED_SECTIONS],
    ))
    lines.append("")
    lines.append(f"- 段落顺序："
                 f"{'→'.join(bundle.structure_metrics.get('section_order', []))}")
    lines.append(f"- 缺失段落："
                 f"{bundle.structure_metrics.get('missing_sections') or '无'}")
    lines.append(f"- 顺序正确：{bundle.structure_metrics.get('order_valid')}")
    lines.append(f"- 各段连续：{bundle.structure_metrics.get('contiguous')}")
    lines.append("")
    lines.append("## 2. 逐页讲稿")
    lines.append("")
    for slide in bundle.slides:
        timing = None
        for item in bundle.timings:
            if item.slide_id == slide.slide_id:
                timing = item
                break
        minutes = timing.minutes if timing is not None else 0.0
        cumulative = timing.cumulative_minutes if timing is not None else 0.0
        lines.append(f"### 第 {slide.index} 页 · {slide.title}")
        lines.append("")
        lines.append(f"- 页号：{slide.slide_id}｜"
                     f"段落：{section_label(slide.section)}")
        lines.append(f"- 主题：{slide.topic}")
        lines.append(f"- 来源要点：{slide.source_point_id or '未登记'}")
        lines.append(f"- 讲稿时长估算：{minutes:.4f} 分钟"
                     f"（累计 {cumulative:.4f} / "
                     f"{bundle.constraints.total_minutes:.4f} 分钟）")
        lines.append("")
        lines.append("上屏要点：")
        lines.append("")
        for bullet in slide.bullets:
            lines.append(f"- {bullet}")
        lines.append("")
        lines.append("讲稿：")
        lines.append("")
        if slide.script:
            for sentence in slide.script:
                lines.append(f"- {sentence}")
        else:
            lines.append("- （本页未登记讲稿要点）")
        lines.append("")
    lines.append("## 3. 逐页时长表")
    lines.append("")
    lines.append(io.markdown_table(
        ["页号", "段落", "标题", "语速单位", "语速(词/分)", "本页分钟",
         "累计分钟", "单页上限内", "总时长内"],
        [[item.slide_id, section_label(item.section), item.title,
          item.script_units, item.words_per_minute,
          f"{item.minutes:.4f}", f"{item.cumulative_minutes:.4f}",
          "是" if item.within_page_budget else "否",
          "是" if item.within_total_budget else "否"]
         for item in bundle.timings],
    ))
    lines.append("")
    lines.append("## 4. 需要压缩的页")
    lines.append("")
    if bundle.compression_plan:
        lines.append(io.markdown_table(
            ["页号", "段落", "标题", "需裁剪分钟", "需裁剪语速单位"],
            [[item["slide_id"], section_label(item["section"]),
              item["title"], f"{item['minutes_to_cut']:.4f}",
              item["units_to_cut"]] for item in bundle.compression_plan],
        ))
    else:
        lines.append("总时长未超限，无需压缩。")
    lines.append("")
    lines.append("## 5. 核对结论清单")
    lines.append("")
    if bundle.findings:
        lines.append(io.markdown_table(
            ["级别", "代码", "对象", "说明", "证据"],
            [[item.severity, item.code, item.subject, item.detail,
              item.evidence] for item in bundle.findings],
        ))
    else:
        lines.append("本次核对未发现阻断性问题或提示项。")
        lines.append("")
    lines.append("## 6. 边界声明")
    lines.append("")
    lines.append("1. 本程序只做答辩稿的结构层核对与时长估算，不评价学术贡献。")
    lines.append("2. 时长估算按讲稿词数与语速折算，不代表现场真实语速。")
    lines.append("3. 局限单独成页的判定基于文本归属与内容来源两条可复算信号。")
    lines.append("4. 上游 097 缺失时如实记为不可用，不推断其内容。")
    lines.append("5. 自检模式使用合成材料，其产物不是研究证据。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 14. 产物渲染：结构化 JSON 与 CSV
# ---------------------------------------------------------------------------


def render_deck_json(bundle: DeckBundle,
                     pdf_validation: Mapping[str, Any]) -> dict[str, Any]:
    """结构化答辩稿报告（JSON 载荷）。"""
    payload = bundle.to_dict()
    payload["pdf_validation"] = dict(pdf_validation)
    payload["spec"] = {
        "step": STEP_NUM,
        "slug": SLUG,
        "duty": spec_of(STEP_NUM).duty,
        "inputs": spec_of(STEP_NUM).inputs,
        "outputs": spec_of(STEP_NUM).outputs,
        "acceptance": spec_of(STEP_NUM).acceptance,
        "artifact_rel": spec_of(STEP_NUM).artifact_rel,
    }
    payload["structure_tag"] = STRUCTURE_TAG
    payload["one_topic_tag"] = ONE_TOPIC_TAG
    payload["limitation_tag"] = LIMITATION_TAG
    payload["timing_tag"] = TIMING_TAG
    payload["scope_statement"] = SCOPE_STATEMENT
    payload["upstream_statement"] = UPSTREAM_STATEMENT
    payload["slide_total"] = len(bundle.slides)
    payload["disclaimers"] = [
        SCOPE_STATEMENT,
        UPSTREAM_STATEMENT,
        "四段式齐全只说明版面结构完整，不代表研究贡献成立。",
        "时长估算只反映讲稿词数与语速的折算，不替代现场演练。",
        "局限单独成页的判定基于可复算的文本归属信号，最终判断仍由作者与"
        "导师确认。",
        "自检模式使用合成材料，其产物不是研究证据。",
    ]
    return payload


def structure_rows(bundle: DeckBundle) -> list[dict[str, Any]]:
    """逐页结构核对表（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    topic_map = bundle.topic_metrics.get("page_topic_map", {})
    for slide in bundle.slides:
        details = topic_map.get(slide.slide_id, [])
        attributed = sorted({str(item.get("section"))
                             for item in details
                             if item.get("section")})
        # 只有当「外来要点包含度」真的越过阈值，才算本页混入了别处的内容。
        foreign = sorted({str(item.get("foreign_point_id"))
                          for item in details
                          if item.get("foreign_point_id")
                          and _as_float(item.get("foreign_coverage"))
                          >= FOREIGN_CONTAINMENT_MIN})
        rows.append({
            "slide_id": slide.slide_id,
            "slide_index": slide.index,
            "section": slide.section,
            "section_label": section_label(slide.section),
            "title": slide.title,
            "topic": slide.topic,
            "bullet_total": len(slide.bullets),
            "script_lines": len(slide.script),
            "attributed_sections": "、".join(attributed) or "-",
            "foreign_point_ids": "、".join(foreign) or "-",
            "source_point_id": slide.source_point_id,
            "single_topic": "1" if len(attributed) <= 1 and not foreign else "0",
            "is_limitation_page": "1" if slide.section == SECTION_LIMITATION
            else "0",
        })
    return rows


def timing_rows(bundle: DeckBundle) -> list[dict[str, Any]]:
    """逐页时长表（CSV 明细）。"""
    return [{
        "slide_id": item.slide_id,
        "slide_index": index + 1,
        "section": item.section,
        "section_label": section_label(item.section),
        "title": item.title,
        "script_units": item.script_units,
        "words_per_minute": item.words_per_minute,
        "minutes": f"{item.minutes:.4f}",
        "cumulative_minutes": f"{item.cumulative_minutes:.4f}",
        "page_budget_minutes": f"{item.page_budget_minutes:.4f}",
        "within_page_budget": "1" if item.within_page_budget else "0",
        "within_total_budget": "1" if item.within_total_budget else "0",
    } for index, item in enumerate(bundle.timings)]


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]
                             ) -> dict[str, Any]:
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


def render_verification_payload(bundle: DeckBundle,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any]
                                ) -> dict[str, Any]:
    """核验记录：产物清单、复算结论与边界说明。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "overall_state": bundle.overall_state,
        "artifact_count": len(artifact_records),
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed": dict(recomputed),
        "slide_total": len(bundle.slides),
        "estimated_total_minutes":
            bundle.timing_metrics.get("estimated_total_minutes"),
        "requires_human": True,
        "human_gate_state": bundle.human_gate_state,
        "error_finding_total": len(bundle.error_findings()),
        "warning_finding_total": len(bundle.warning_findings()),
        "offline": True,
        "note": ("本步只做答辩稿的结构层核对与时长估算：四段式、一页一事、"
                 "局限单独成页与时长上限全部由输入材料与上游产物复算得到；"
                 "不评价学术贡献、不代写研究结论、不代替作者上台答辩。"),
    }


# ---------------------------------------------------------------------------
# 15. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取答辩材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读 097 学位论文整合稿（可选）；缺失不算失败，如实记 available=false。"""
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
            "byte_length": 0,
            "page_count": 0,
            "detail": "",
            "reason": (f"上游 {UPSTREAM_STEP:03d} 产物不存在（按可选输入处理，"
                       "不推断其内容）"),
        }
    names: list[str] = []
    digest = ""
    detail = ""
    byte_length = 0
    page_count = 0
    try:
        base = view.path
        if base.is_file():
            files = [base]
            names = [base.name]
            payload = base.read_bytes()
            byte_length = len(payload)
            digest = io.sha256_bytes(payload)
            validation = validate_pdf_bytes(payload)
            page_count = _as_int(validation.get("page_count_declared"), 0)
            detail = (f"单文件上游，{byte_length} 字节，"
                      f"PDF 校验 all_ok={validation.get('all_ok')}")
        else:
            files = sorted(path for path in base.rglob("*")
                           if path.is_file() and not path.name.startswith("."))
            names = [path.relative_to(base).as_posix() for path in files]
            byte_length = sum(path.stat().st_size for path in files)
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
        "byte_length": byte_length,
        "page_count": page_count,
        "file_names": names,
        "detail": detail,
        "reason": "",
    }


# ---------------------------------------------------------------------------
# 16. 内嵌自测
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


def _selftest_material() -> dict[str, Any]:
    """自检用合成材料（仅用于 self_test，不写盘、不作为研究证据）。

    四段之间刻意使用互不重叠的实义词（alpha/beta/gamma/delta 系列），
    这样「归属度比对」与「外来内容包含度」在自检中有确定的期望值；任何
    一处都不得被当作研究证据或结论。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "defense": {
            "title": "Synthetic Defense Deck",
            "presenter": "Synthetic Candidate B",
            "occasion": "Synthetic Review Committee",
        },
        "constraints": {
            "total_minutes": 15,
            "minutes_per_slide": 2,
            "words_per_minute": 120,
            "max_slides": 12,
            "max_bullets_per_slide": 4,
            "order_mode": ORDER_AS_LISTED,
        },
        "points": [
            {
                "point_id": "Q1",
                "section": SECTION_QUESTION,
                "topic": "alpha gap",
                "title": "Alpha gap in the synthetic ledger",
                "bullets": [
                    "alpha drift inflates the synthetic cohort totals",
                    "alpha accounting leaves the synthetic tail untracked",
                ],
                "source": "chapter-1",
            },
            {
                "point_id": "M1",
                "section": SECTION_METHOD,
                "topic": "beta procedure",
                "title": "Beta calibration procedure",
                "bullets": [
                    "beta calibration fixes the synthetic instrument scale",
                    "beta calibration replays the synthetic frozen protocol",
                ],
                "source": "chapter-2",
            },
            {
                "point_id": "C1",
                "section": SECTION_CONTRIBUTION,
                "topic": "gamma release",
                "title": "Gamma reusable checklist",
                "bullets": [
                    "gamma checklist packages the synthetic audit trail",
                    "gamma checklist travels with the synthetic handover note",
                ],
                "source": "chapter-3",
            },
            {
                "point_id": "L1",
                "section": SECTION_LIMITATION,
                "topic": "delta boundary",
                "title": "Delta boundary of the synthetic scope",
                "bullets": [
                    "delta boundary limits the synthetic single-site cohort",
                    "delta boundary forbids the synthetic cross-site claim",
                ],
                "source": "chapter-4",
            },
        ],
        "talk_script": {
            "entries": {
                "Q1": [
                    "Synthetic opening line about the alpha gap.",
                    "Synthetic second line about the alpha accounting.",
                ],
                "M1": [
                    "Synthetic line about the beta calibration.",
                    "Synthetic line about the beta protocol replay.",
                ],
                "C1": [
                    "Synthetic line about the gamma checklist.",
                    "Synthetic line about the gamma handover.",
                ],
                "L1": [
                    "Synthetic line about the delta boundary.",
                    "Synthetic line about the delta scope limit.",
                ],
            },
            "notes": ["Synthetic note: talk points are synthetic."],
        },
        "human_confirmation": {
            "confirmed_by": "Synthetic Candidate B",
            "confirmed_at": "2026-11-16T09:30:00+00:00",
            "note": "Synthetic confirmation of the defense deck.",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数据模型往返、输入解析的异常
    分支、四段式结构（缺段/错序/段落穿插）、一页一事（混页/超载/空页/标题
    错配）、局限单独成页（缺页/混页/拆散）、时长估算与压缩方案、
    PDF 字节结构与 xref 偏移自校验（含负例）、产物渲染。
    """
    cases: list[dict[str, Any]] = []

    # ---- A. 文本与相似度内核（已知参考值） ----
    cases.append(_case("levenshtein_known",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_equal", levenshtein("same", "same"), 0))
    cases.append(_case("levenshtein_empty_left", levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_known",
                       _round(normalized_similarity("abc", "abd")), 0.6667))
    cases.append(_case("jaccard_known", _round(jaccard({1, 2}, {2, 3})), 0.3333))
    cases.append(_case("jaccard_empty_union", jaccard(set(), set()), 0.0))
    cases.append(_case("containment_known",
                       _round(containment({1, 2, 3}, {1, 2})), 1.0))
    cases.append(_case("containment_empty", containment({1}, set()), 0.0))
    cases.append(_case("token_coverage_known",
                       _round(token_coverage({"a", "b"}, {"a", "b", "c"})), 1.0))
    cases.append(_case("token_coverage_half",
                       _round(token_coverage({"a", "b"}, {"a"})), 0.5))
    cases.append(_case("token_coverage_empty", token_coverage(set(), {"a"}),
                       0.0))
    cases.append(_case("shingle_similarity_identical",
                       _round(shingle_similarity("alpha beta", "alpha beta")),
                       1.0))
    cases.append(_case("shingle_similarity_disjoint",
                       _round(shingle_similarity("alpha", "zzzz")), 0.0))
    cases.append(_case("cosine_similarity_identical",
                       _round(cosine_similarity("alpha beta", "alpha beta")),
                       1.0))
    cases.append(_case("cosine_similarity_disjoint",
                       _round(cosine_similarity("alpha", "omega")), 0.0))
    cases.append(_case("sha256_text_known",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_obj_key_order_invariant",
                       sha256_obj({"a": 1, "b": 2}) == sha256_obj(
                           {"b": 2, "a": 1}), True))
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b  "), "a b"))
    cases.append(_case("normalize_title_strips_punctuation",
                       normalize_title("1.2 Method: control"),
                       "1 2 method control"))
    cases.append(_case("compact_text_removes_spaces",
                       compact_text("Q-1 A"), "q1a"))
    cases.append(_case("token_set_latin", sorted(token_set("Alpha Beta")),
                       ["alpha", "beta"]))
    cases.append(_case("content_tokens_drops_stopwords",
                       "the" in content_tokens("the sample"), False))
    cases.append(_case("content_tokens_drops_short_latin",
                       "ab" in content_tokens("ab sample"), False))
    cases.append(_case("content_tokens_keeps_long_latin",
                       "sample" in content_tokens("ab sample"), True))
    cases.append(_case("content_tokens_cjk_bigrams",
                       sorted(content_tokens("测试文本")),
                       ["文本", "测试", "测试文本", "试文"]))
    cases.append(_case("content_tokens_cjk_single_char",
                       sorted(content_tokens("测")), ["测"]))
    cases.append(_case("term_frequencies_counts",
                       term_frequencies("a a b")["a"], 2))
    cases.append(_case("split_paragraphs_two",
                       len(split_paragraphs("first block\n\nsecond block")), 2))
    cases.append(_case("split_paragraphs_single",
                       len(split_paragraphs("only one line")), 1))
    cases.append(_case("strip_bullet_marker_removes_dash",
                       strip_bullet_marker("- alpha item"), "alpha item"))
    cases.append(_case("strip_bullet_marker_removes_number",
                       strip_bullet_marker("1. alpha item"), "alpha item"))
    cases.append(_case("strip_bullet_marker_keeps_plain",
                       strip_bullet_marker("alpha item"), "alpha item"))
    cases.append(_case("percentile_median_known",
                       _round(_percentile([1.0, 2.0, 3.0, 4.0], 0.5)), 2.5))
    cases.append(_case("percentile_empty", _percentile([], 0.5), 0.0))
    cases.append(_case("mean_known", _round(_mean([1.0, 2.0, 3.0])), 2.0))
    cases.append(_case("sample_std_known",
                       _round(_sample_std([2, 4, 4, 4, 5, 5, 7, 9])), 2.1381))
    cases.append(_case("sample_std_single", _sample_std([5.0]), 0.0))
    cases.append(_case("speech_units_latin",
                       count_speech_units("alpha beta gamma"), 3))
    cases.append(_case("speech_units_cjk",
                       count_speech_units("测试文本"), 4))
    cases.append(_case("speech_units_mixed",
                       count_speech_units("测试 alpha"), 3))
    cases.append(_case("speech_units_empty", count_speech_units("   "), 0))
    cases.append(_case("estimate_minutes_known",
                       estimate_minutes(240, 120), 2.0))
    cases.append(_case("estimate_minutes_half",
                       estimate_minutes(90, 120), 0.75))
    cases.append(_case("normalize_section_alias_cn",
                       normalize_section("问题"), SECTION_QUESTION))
    cases.append(_case("normalize_section_alias_en",
                       normalize_section("Limitations"), SECTION_LIMITATION))
    cases.append(_case("normalize_section_unknown",
                       normalize_section("appendix"), "appendix"))
    parsed_ts = parse_timestamp("2026-11-16T10:30:00+08:00")
    cases.append(_case("timestamp_hour", parsed_ts.hour, 10))
    cases.append(_case("timestamp_has_timezone", parsed_ts.tzinfo is not None,
                       True))
    cases.append(_expect_raises("timestamp_invalid_raises", ValueError,
                                lambda: parse_timestamp("2026/11/16")))
    cases.append(_case("contains_any_marker_hit",
                       contains_any_marker("this work is 未发表 yet",
                                           ["未发表", "UNPUBLISHED"]),
                       ["未发表"]))
    cases.append(_case("contains_any_marker_miss",
                       contains_any_marker("all released", ["未发表"]), []))
    cases.append(_case("as_bool_true_text", _as_bool("yes"), True))
    cases.append(_case("as_bool_default", _as_bool("unknown", default=True),
                       True))
    cases.append(_case("as_int_from_text", _as_int(" 42 "), 42))
    cases.append(_case("as_int_bad_text", _as_int("4x2", default=-1), -1))
    cases.append(_case("as_float_from_text", _round(_as_float("1.5")), 1.5))
    cases.append(_case("as_float_bad_text",
                       _round(_as_float("x", default=2.5)), 2.5))
    cases.append(_case("as_text_list_from_string",
                       _as_text_list("a, b ,c"), ["a", "b", "c"]))
    cases.append(_case("section_label_question",
                       section_label(SECTION_QUESTION), "问题"))
    cases.append(_case("section_label_unknown_fallback",
                       section_label("appendix"), "appendix"))

    # ---- B. 数据模型往返 ----
    material = _selftest_material()
    parsed = parse_input(material)
    point = parsed["points"][0]
    script = parsed["talk_script"]
    cases.append(_case("point_roundtrip",
                       ThesisPoint.from_dict(point.to_dict()).to_dict(),
                       point.to_dict()))
    cases.append(_case("constraints_roundtrip",
                       DeckConstraints.from_dict(
                           parsed["constraints"].to_dict()).to_dict(),
                       parsed["constraints"].to_dict()))
    cases.append(_case("script_roundtrip",
                       TalkScript.from_dict(script.to_dict()).to_dict(),
                       script.to_dict()))
    slide_probe = Slide(slide_id="S01", section=SECTION_METHOD,
                         topic="beta procedure", title="Beta probe",
                         bullets=["beta calibration"],
                         script=["Synthetic line"],
                         source_point_id="M1", index=1)
    cases.append(_case("slide_roundtrip",
                       Slide.from_dict(slide_probe.to_dict()).to_dict(),
                       slide_probe.to_dict()))
    finding_probe = AuditFinding(code=CODE_MISSING_SECTION,
                                 severity=SEVERITY_ERROR, subject="method")
    cases.append(_case("finding_roundtrip",
                       AuditFinding.from_dict(
                           finding_probe.to_dict()).to_dict(),
                       finding_probe.to_dict()))
    timing_probe = PageTiming(slide_id="S01", section=SECTION_METHOD,
                               title="Beta probe", script_units=120,
                               minutes=1.0, cumulative_minutes=1.0)
    cases.append(_case("timing_roundtrip",
                       PageTiming.from_dict(
                           timing_probe.to_dict()).to_dict(),
                       timing_probe.to_dict()))
    cases.append(_case("pdfdocument_roundtrip",
                       PDFDocument.from_dict(
                           PDFDocument(payload=b"x").to_dict()).to_dict()
                       ["page_count"], 0))

    # ---- C. 输入解析 ----
    cases.append(_case("parse_point_count", len(parsed["points"]), 4))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("parse_defense_title", parsed["defense_title"],
                       "Synthetic Defense Deck"))
    cases.append(_case("parse_constraints_total_minutes",
                       parsed["constraints"].total_minutes, 15.0))
    cases.append(_case("parse_constraints_wpm",
                       parsed["constraints"].words_per_minute, 120))
    cases.append(_case("parse_script_entry_count",
                       parsed["talk_script"].total_lines(), 8))
    duplicate_point = _deep_copy(material)
    duplicate_point["points"][1]["point_id"] = "Q1"
    cases.append(_expect_raises("duplicate_point_id_raises",
                                PointStructureError,
                                lambda: parse_input(duplicate_point)))
    missing_topic = _deep_copy(material)
    missing_topic["points"][0].pop("topic")
    cases.append(_expect_raises("missing_topic_raises",
                                PointStructureError,
                                lambda: parse_input(missing_topic)))
    missing_title = _deep_copy(material)
    missing_title["points"][0].pop("title")
    cases.append(_expect_raises("missing_point_title_raises",
                                PointStructureError,
                                lambda: parse_input(missing_title)))
    empty_bullets = _deep_copy(material)
    empty_bullets["points"][0]["bullets"] = []
    cases.append(_expect_raises("empty_point_bullets_raises",
                                PointStructureError,
                                lambda: parse_input(empty_bullets)))
    missing_section = _deep_copy(material)
    missing_section["points"][0].pop("section")
    cases.append(_expect_raises("missing_point_section_raises",
                                PointStructureError,
                                lambda: parse_input(missing_section)))
    cases.append(_expect_raises("empty_points_raises", PointStructureError,
                                lambda: parse_input({"points": []})))
    bad_script = _deep_copy(material)
    bad_script["talk_script"]["entries"]["Q1"] = 123
    cases.append(_expect_raises("bad_script_type_raises", TalkScriptError,
                                lambda: parse_input(bad_script)))
    bad_total = _deep_copy(material)
    bad_total["constraints"]["total_minutes"] = 0
    cases.append(_expect_raises("bad_total_minutes_raises", ConstraintError,
                                lambda: parse_input(bad_total)))
    bad_wpm = _deep_copy(material)
    bad_wpm["constraints"]["words_per_minute"] = -5
    cases.append(_expect_raises("bad_words_per_minute_raises", ConstraintError,
                                lambda: parse_input(bad_wpm)))
    bad_order = _deep_copy(material)
    bad_order["constraints"]["order_mode"] = "random"
    cases.append(_expect_raises("bad_order_mode_raises", ConstraintError,
                                lambda: parse_input(bad_order)))
    cases.append(_expect_raises("non_object_input_raises", SlidesSchemaError,
                                lambda: parse_input([1, 2, 3])))

    # ---- D. 正常分支：四段齐全、顺序正确、时限内 ----
    bundle = build_deck_bundle(parsed, upstream={
        "step": UPSTREAM_STEP, "available": False,
        "path": "", "reason": "selftest: upstream intentionally absent",
    }, generated_at="2026-11-16T10:00:00+00:00", mode="selftest",
        data_origin=DATA_ORIGIN_SELFTEST)
    cases.append(_case("bundle_slide_total", len(bundle.slides), 4))
    cases.append(_case("bundle_section_order",
                       bundle.structure_metrics["section_order"],
                       list(REQUIRED_SECTIONS)))
    cases.append(_case("bundle_missing_sections",
                       bundle.structure_metrics["missing_sections"], []))
    cases.append(_case("bundle_order_valid",
                       bundle.structure_metrics["order_valid"], True))
    cases.append(_case("bundle_contiguous",
                       bundle.structure_metrics["contiguous"], True))
    cases.append(_case("bundle_section_page_counts",
                       bundle.structure_metrics["section_page_counts"],
                       {SECTION_QUESTION: 1, SECTION_METHOD: 1,
                        SECTION_CONTRIBUTION: 1, SECTION_LIMITATION: 1}))
    cases.append(_case("bundle_mixed_topic_pages",
                       bundle.topic_metrics["mixed_topic_page_total"], 0))
    cases.append(_case("bundle_overloaded_pages",
                       bundle.topic_metrics["overloaded_page_total"], 0))
    cases.append(_case("bundle_limitation_pages",
                       bundle.limitation_metrics["limitation_page_total"], 1))
    cases.append(_case("bundle_limitation_contiguous",
                       bundle.limitation_metrics["limitation_contiguous"], True))
    cases.append(_case("bundle_limitation_mixed",
                       bundle.limitation_metrics["mixed_total"], 0))
    cases.append(_case("bundle_estimated_minutes",
                       bundle.timing_metrics["estimated_total_minutes"], 0.4333))
    cases.append(_case("bundle_within_budget",
                       bundle.timing_metrics["within_budget"], True))
    cases.append(_case("bundle_compression_empty",
                       len(bundle.compression_plan), 0))
    cases.append(_case("bundle_overall_ready",
                       bundle.overall_state, STATE_READY))
    cases.append(_case("bundle_no_error_finding",
                       len(bundle.error_findings()), 0))
    cases.append(_case("bundle_warning_present",
                       len(bundle.warning_findings()) >= 1, True))
    cases.append(_case("bundle_human_gate_confirmed",
                       bundle.human_gate_state, HUMAN_CONFIRMED))
    cases.append(_case("bundle_fingerprint_length", len(bundle.fingerprint),
                       64))
    cases.append(_case("bundle_timing_row_count", len(bundle.timings), 4))
    cases.append(_case("bundle_bundle_roundtrip",
                       DeckBundle.from_dict(
                           bundle.to_dict()).to_dict(), bundle.to_dict()))

    # ---- E. 分支：缺段 ----
    missing_section_material = _deep_copy(material)
    missing_section_material["points"] = [
        item for item in missing_section_material["points"]
        if item["section"] != SECTION_METHOD]
    missing_bundle = build_deck_bundle(parse_input(missing_section_material))
    missing_codes = [item.code for item in missing_bundle.error_findings()]
    cases.append(_case("branch_missing_section_code",
                       CODE_MISSING_SECTION in missing_codes, True))
    cases.append(_case("branch_missing_section_subject",
                       any(item.subject == SECTION_METHOD
                           for item in missing_bundle.error_findings()), True))
    cases.append(_case("branch_missing_section_state",
                       missing_bundle.overall_state, STATE_NEEDS_REWORK))
    cases.append(_case("branch_missing_section_count",
                       len(missing_bundle.structure_metrics[
                           "missing_sections"]), 1))

    # ---- F. 分支：顺序错 ----
    swapped = _deep_copy(material)
    swapped["points"][1], swapped["points"][2] = \
        swapped["points"][2], swapped["points"][1]
    swapped_bundle = build_deck_bundle(parse_input(swapped))
    swapped_codes = [item.code for item in swapped_bundle.error_findings()]
    cases.append(_case("branch_order_invalid_code",
                       CODE_SECTION_ORDER_INVALID in swapped_codes, True))
    cases.append(_case("branch_order_invalid_flag",
                       swapped_bundle.structure_metrics["order_valid"], False))
    cases.append(_case("branch_order_invalid_state",
                       swapped_bundle.overall_state, STATE_NEEDS_REWORK))
    reordered = build_deck_bundle(parse_input(swapped), config={
        "defense_order_mode": ORDER_BY_SECTION})
    cases.append(_case("branch_order_by_section_fixes",
                       reordered.structure_metrics["order_valid"], True))
    cases.append(_case("branch_order_by_section_state",
                       reordered.overall_state, STATE_READY))

    # ---- G. 分支：段落被穿插 ----
    interleaved = _deep_copy(material)
    interleaved["points"].insert(2, {
        "point_id": "Q2",
        "section": SECTION_QUESTION,
        "topic": "alpha second",
        "title": "Alpha second question page",
        "bullets": ["alpha drift reappears on the synthetic cohort"],
        "source": "chapter-1",
    })
    interleaved_bundle = build_deck_bundle(parse_input(interleaved))
    interleaved_codes = [item.code
                         for item in interleaved_bundle.error_findings()]
    cases.append(_case("branch_interleaved_code",
                       CODE_SECTION_INTERLEAVED in interleaved_codes, True))
    cases.append(_case("branch_interleaved_metric",
                       interleaved_bundle.structure_metrics["contiguous"],
                       False))

    # ---- H. 分支：一页多事（把别页要点搬进本页） ----
    mixed = _deep_copy(material)
    mixed["points"][0]["bullets"].append(
        "beta calibration fixes the synthetic instrument scale")
    mixed_bundle = build_deck_bundle(parse_input(mixed))
    mixed_codes = [item.code for item in mixed_bundle.error_findings()]
    cases.append(_case("branch_mixed_topic_code",
                       CODE_MIXED_TOPIC_PAGE in mixed_codes, True))
    cases.append(_case("branch_mixed_topic_pages",
                       mixed_bundle.topic_metrics["mixed_topic_page_total"] >= 1,
                       True))
    cases.append(_case("branch_mixed_topic_state",
                       mixed_bundle.overall_state, STATE_NEEDS_REWORK))
    overloaded = _deep_copy(material)
    overloaded["points"][0]["bullets"] = [
        "alpha item one", "alpha item two", "alpha item three",
        "alpha item four", "alpha item five"]
    overloaded_bundle = build_deck_bundle(parse_input(overloaded))
    cases.append(_case("branch_overloaded_code",
                       any(item.code == CODE_PAGE_OVERLOADED
                           for item in overloaded_bundle.error_findings()),
                       True))
    cases.append(_case("branch_overloaded_count",
                       overloaded_bundle.topic_metrics[
                           "overloaded_page_total"], 1))
    empty_page = _deep_copy(material)
    empty_page["points"][0]["title"] = "Beta calibration procedure"
    empty_page_bundle = build_deck_bundle(parse_input(empty_page))
    cases.append(_case("branch_title_mismatch_code",
                       any(item.code == CODE_TITLE_SECTION_MISMATCH
                           for item in empty_page_bundle.error_findings()), True))
    empty_slide = Slide(slide_id="S01", section=SECTION_QUESTION,
                        title="", bullets=[], script=[], index=1)
    empty_findings, _empty_metrics = audit_single_topic(
        [empty_slide], build_exclusive_vocabularies(
            build_section_vocabularies(parsed["points"])), {},
        parsed["constraints"])
    cases.append(_case("branch_empty_page_code",
                       any(item.code == CODE_EMPTY_PAGE
                           for item in empty_findings), True))

    # ---- I. 分支：局限混页 / 缺页 / 拆散 ----
    limitation_mixed = _deep_copy(material)
    limitation_mixed["points"][0]["bullets"].append(
        "delta boundary limits the synthetic single-site cohort")
    limitation_mixed_bundle = build_deck_bundle(parse_input(limitation_mixed))
    cases.append(_case("branch_limitation_mixed_code",
                       any(item.code == CODE_LIMITATION_MIXED
                           for item in limitation_mixed_bundle.error_findings()),
                       True))
    cases.append(_case("branch_limitation_mixed_count",
                       limitation_mixed_bundle.limitation_metrics["mixed_total"]
                       >= 1, True))
    no_limitation = _deep_copy(material)
    no_limitation["points"] = [
        item for item in no_limitation["points"]
        if item["section"] != SECTION_LIMITATION]
    no_limitation_bundle = build_deck_bundle(parse_input(no_limitation))
    cases.append(_case("branch_limitation_missing_code",
                       any(item.code == CODE_LIMITATION_PAGE_MISSING
                           for item in no_limitation_bundle.error_findings()),
                       True))
    cases.append(_case("branch_limitation_missing_count",
                       no_limitation_bundle.limitation_metrics[
                           "limitation_page_total"], 0))
    split_limitation = _deep_copy(material)
    split_limitation["points"].append({
        "point_id": "L2",
        "section": SECTION_LIMITATION,
        "topic": "delta followup",
        "title": "Delta follow-up boundary page",
        "bullets": ["delta followup bounds the synthetic second cohort"],
        "source": "chapter-4",
    })
    split_limitation["points"].insert(4, {
        "point_id": "C2",
        "section": SECTION_CONTRIBUTION,
        "topic": "gamma extra",
        "title": "Gamma extra contribution page",
        "bullets": ["gamma checklist extends the synthetic handover note"],
        "source": "chapter-3",
    })
    split_bundle = build_deck_bundle(parse_input(split_limitation))
    cases.append(_case("branch_limitation_split_code",
                       any(item.code == CODE_LIMITATION_SPLIT
                           for item in split_bundle.error_findings()), True))
    cases.append(_case("branch_limitation_split_contiguous",
                       split_bundle.limitation_metrics["limitation_contiguous"],
                       False))

    # ---- J. 分支：超时长与压缩方案 ----
    over_time = _deep_copy(material)
    over_time["talk_script"]["entries"]["M1"] = [
        " ".join(["beta"] * 200),
        " ".join(["calibration"] * 200),
    ]
    over_time["constraints"]["total_minutes"] = 2
    over_time_bundle = build_deck_bundle(parse_input(over_time))
    over_time_codes = [item.code
                       for item in over_time_bundle.error_findings()]
    cases.append(_case("branch_over_time_code",
                       CODE_TOTAL_TIME_EXCEEDED in over_time_codes, True))
    cases.append(_case("branch_over_time_not_within_budget",
                       over_time_bundle.timing_metrics["within_budget"], False))
    cases.append(_case("branch_over_time_compression_nonempty",
                       len(over_time_bundle.compression_plan) >= 1, True))
    cases.append(_case("branch_over_time_compression_target",
                       over_time_bundle.compression_plan[0]["slide_id"],
                       "S02"))
    cases.append(_case("branch_over_time_deficit_positive",
                       over_time_bundle.timing_metrics["deficit_minutes"] > 0,
                       True))
    over_page = _deep_copy(material)
    over_page["constraints"]["minutes_per_slide"] = 0.05
    over_page_bundle = build_deck_bundle(parse_input(over_page))
    cases.append(_case("branch_over_page_code",
                       any(item.code == CODE_PAGE_TIME_EXCEEDED
                           for item in over_page_bundle.error_findings()),
                       True))
    cases.append(_case("branch_over_page_count",
                       over_page_bundle.timing_metrics["over_page_total"] >= 1,
                       True))
    too_many_slides = _deep_copy(material)
    too_many_slides["constraints"]["max_slides"] = 2
    too_many_slides_bundle = build_deck_bundle(parse_input(too_many_slides))
    cases.append(_case("branch_slide_count_exceeded_code",
                       any(item.code == CODE_SLIDE_COUNT_EXCEEDED
                           for item in too_many_slides_bundle.error_findings()),
                       True))
    missing_script = _deep_copy(material)
    missing_script["talk_script"]["entries"].pop("C1")
    missing_script_bundle = build_deck_bundle(parse_input(missing_script))
    cases.append(_case("branch_missing_script_code",
                       any(item.code == CODE_SPEECH_SCRIPT_MISSING
                           for item in missing_script_bundle.error_findings()),
                       True))

    # ---- K. 上游可用性如实记录 ----
    upstream_available = build_deck_bundle(parsed, upstream={
        "step": UPSTREAM_STEP, "available": True,
        "path": "097_thesis_integration/outputs/097_thesis_draft.pdf",
        "reason": "",
    })
    cases.append(_case("upstream_available_no_issue",
                       any(item.code == CODE_UPSTREAM_UNAVAILABLE
                           for item in upstream_available.findings), False))
    upstream_missing = build_deck_bundle(parsed, upstream={
        "step": UPSTREAM_STEP, "available": False, "path": "",
        "reason": "artifact absent",
    })
    cases.append(_case("upstream_unavailable_code",
                       any(item.code == CODE_UPSTREAM_UNAVAILABLE
                           for item in upstream_missing.findings), True))

    # ---- L. PDF 字节结构与 xref 偏移 ----
    pages = slides_pdf_pages(bundle)
    cases.append(_case("pdf_pages_equal_slides", len(pages),
                       len(bundle.slides)))
    document = build_slides_pdf(
        pages, title="Synthetic Defense Deck",
        author="Synthetic Candidate B",
        creation_date="2026-11-16T10:00:00+00:00")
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
    cases.append(_case("pdf_ascii_only", validation["ascii_decodable"], True))
    cases.append(_case("pdf_validation_all_ok", validation["all_ok"], True))
    cases.append(_case("pdf_object_offsets_valid",
                       validation["object_offsets_valid"], True))
    cases.append(_case("pdf_startxref_valid",
                       validation["startxref_offset_valid"], True))
    cases.append(_case("pdf_size_matches", validation["size_matches"], True))
    cases.append(_case("pdf_length_consistent",
                       validation["length_fields_consistent"], True))
    cases.append(_case("pdf_page_count_matches_slides",
                       document.page_count, len(bundle.slides)))
    cases.append(_case("pdf_declared_page_count",
                       validation["page_count_declared"], len(bundle.slides)))
    cases.append(_case("pdf_page_count_matches_streams",
                       validation["page_count_matches_streams"], True))
    cases.append(_case("pdf_stream_count_equals_slides",
                       validation["stream_count"], len(bundle.slides)))
    cases.append(_case("pdf_offsets_roundtrip",
                       pdf_object_offsets(document.payload),
                       document.object_offsets))
    cases.append(_case("pdf_offsets_point_at_objects",
                       all(document.payload[offset:offset + len(f"{oid} 0 obj")]
                           == f"{oid} 0 obj".encode("ascii")
                           for oid, offset
                           in document.object_offsets.items()), True))
    cases.append(_case("pdf_xref_offset_equals_startxref",
                       validation["startxref_value"], document.xref_offset))
    cases.append(_case("pdf_object_count_formula",
                       document.object_count, 5 + 2 * document.page_count))
    cases.append(_case("pdf_size_formula", document.size,
                       document.object_count + 1))
    cases.append(_case("pdf_endobj_count_matches",
                       validation["endobj_count_matches"], True))
    cases.append(_case("pdf_text_extractable",
                       len(extract_pdf_text(document.payload)) > 0, True))
    cases.append(_case("pdf_text_carries_slide_marker",
                       any("SLIDE 1/4" in line
                           for line in extract_pdf_text(document.payload)),
                       True))
    cases.append(_case("pdf_text_carries_section_label",
                       any("METHOD" in line
                           for line in extract_pdf_text(document.payload)),
                       True))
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
    cases.append(_case("pdf_wrap_rejects_small_width",
                       _expect_raises("pdf_wrap_small", PDFBuildError,
                                      lambda: wrap_for_pdf("x", 4))["passed"],
                       True))
    cases.append(_case("pdf_build_rejects_empty_pages",
                       _expect_raises("pdf_build_empty", PDFBuildError,
                                      lambda: build_slides_pdf(
                                          [], title="t", author="a"))["passed"],
                       True))
    cases.append(_case("pdf_escape_roundtrip",
                       pdf_escape("a(b)c\\d"), "a\\(b\\)c\\\\d"))
    cases.append(_case("ascii_transliterate_cjk",
                       ascii_transliterate("中"), "[U+4E2D]"))
    cases.append(_case("ascii_restore_roundtrip",
                       ascii_restore(ascii_transliterate("答辩 slides")),
                       "答辩 slides"))
    cases.append(_case("pdf_date_string_format",
                       pdf_date_string("2026-11-16T10:00:00+00:00"),
                       "D:20261116100000Z"))
    cases.append(_case("split_oversized_keeps_marker_intact",
                       all(ASCII_MARKER_RE.search(piece) is not None
                           for piece in _split_oversized(
                               "[U+4E2D]" * 6, 12)
                           if piece.startswith("[U+")), True))

    # ---- M. 产物渲染 ----
    markdown = render_script_markdown(bundle)
    cases.append(_case("markdown_has_structure_tag",
                       STRUCTURE_TAG in markdown, True))
    cases.append(_case("markdown_has_one_topic_tag",
                       ONE_TOPIC_TAG in markdown, True))
    cases.append(_case("markdown_has_limitation_tag",
                       LIMITATION_TAG in markdown, True))
    cases.append(_case("markdown_has_timing_tag",
                       TIMING_TAG in markdown, True))
    cases.append(_case("markdown_has_scope_statement",
                       SCOPE_STATEMENT in markdown, True))
    cases.append(_case("markdown_free_of_unfilled_markers",
                       PLACEHOLDER_RE.search(markdown) is None, True))
    cases.append(_case("markdown_page_headings",
                       markdown.count("### 第 ") == len(bundle.slides), True))
    cases.append(_case("markdown_contains_point_titles",
                       all(slide.title in markdown for slide in bundle.slides),
                       True))
    struct_rows = structure_rows(bundle)
    cases.append(_case("structure_rows_count", len(struct_rows),
                       len(bundle.slides)))
    cases.append(_case("structure_rows_single_topic",
                       all(row["single_topic"] == "1" for row in struct_rows),
                       True))
    cases.append(_case("structure_rows_limitation_flag",
                       sum(1 for row in struct_rows
                           if row["is_limitation_page"] == "1"), 1))
    timing_table = timing_rows(bundle)
    cases.append(_case("timing_rows_count", len(timing_table),
                       len(bundle.slides)))
    cases.append(_case("timing_rows_within_budget",
                       all(row["within_total_budget"] == "1"
                           for row in timing_table), True))
    payload = render_deck_json(bundle, validation)
    cases.append(_case("json_payload_state", payload["overall_state"],
                       STATE_READY))
    cases.append(_case("json_payload_has_spec", payload["spec"]["step"],
                       STEP_NUM))
    cases.append(_case("json_payload_slide_total",
                       payload["slide_total"], len(bundle.slides)))
    cases.append(_case("json_payload_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    cases.append(_case("json_payload_has_pdf_validation",
                       "pdf_validation" in payload, True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True, "actual": 1,
                             "expected": 1}])["passed"], 1))
    cases.append(_case("pdf_pages_have_slide_ids",
                       all(any(f"SLIDE {slide.index}/{len(bundle.slides)}" in
                               line
                               for line in extract_pdf_text(document.payload))
                           for slide in bundle.slides), True))
    cases.append(_case("pdf_page_lines_nonempty",
                       all(len(page) > 0 for page in pages), True))
    return cases


# ---------------------------------------------------------------------------
# 17. 步骤类
# ---------------------------------------------------------------------------


class Step098(Step):
    """098 defense_slides：准备答辩 PPT（四段式 / 一页一事 / 局限单独成页 / 时长可控）。"""

    SPEC_NUM = 98  # 与 steps_data.py 的 num=98 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把学位论文整合稿的要点转成可逐页核对的答辩 slides，并把它变成四组"
        "可复算的判定：按「问题 → 方法 → 贡献 → 局限」建立四段式结构，"
        "缺段、错序、段落被穿插均判不合格；用「四段独有词表归属度 + 外来要点"
        "包含度」两条信号核对一页一事，页面混入第二个主题、要点超载、标题与"
        "正文不符均判不合格；要求局限必须单独成页，既不许局限页夹带他段内容，"
        "也不许他页夹带局限内容，局限页还不许被拆散；按每页讲稿词数 ÷ 语速"
        "估算用时，逐页与单页上限、累计与总时长上限比对，超限即判不合格并按"
        "可复算的贪心算法给出需要压缩的页。读取上游 097 学位论文整合稿并把"
        "可用性如实记录。输出合法 PDF 1.4 答辩稿（一页 = 一张幻灯片）、同名"
        "逐页讲稿全文 Markdown、结构化 JSON、逐页时长表 CSV 与逐页结构核对表 "
        "CSV。本步只做结构层核对与时长估算，不评价学术贡献、不代写结论、"
        "不代替作者上台答辩。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: DeckBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.document: PDFDocument | None = None
        self.pdf_validation: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []
        self.recomputed: dict[str, Any] = {}

    # ---------- 配置 ----------
    def _settings(self) -> dict[str, Any]:
        """从 ctx 读取可覆盖的方法学参数。"""
        return {
            "defense_total_minutes": _as_float(self.ctx.config_value(
                "defense_total_minutes"), DEFAULT_TOTAL_MINUTES),
            "defense_minutes_per_slide": _as_float(self.ctx.config_value(
                "defense_minutes_per_slide"), DEFAULT_MINUTES_PER_SLIDE),
            "defense_words_per_minute": _as_int(self.ctx.config_value(
                "defense_words_per_minute"), DEFAULT_WORDS_PER_MINUTE),
            "defense_max_slides": _as_int(self.ctx.config_value(
                "defense_max_slides"), DEFAULT_MAX_SLIDES),
            "defense_max_bullets_per_slide": _as_int(self.ctx.config_value(
                "defense_max_bullets_per_slide"),
                DEFAULT_MAX_BULLETS_PER_SLIDE),
            "defense_order_mode": _as_text(self.ctx.config_value(
                "defense_order_mode")) or ORDER_AS_LISTED,
        }

    def run(self) -> StepResult:
        """装载 → 核对计算 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_STEP])
        payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = build_deck_bundle(
            self.parsed,
            upstream=self.upstream,
            config=self._settings(),
            generated_at=io.utc_now_iso(),
            mode=self.ctx.mode,
            data_origin=data_origin)
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        """写出全部产物并回填结果。"""
        bundle = self.bundle
        if bundle is None:
            raise PDFBuildError("答辩稿核对结果未生成，拒绝写出空产物")
        store = self.store

        pages = slides_pdf_pages(bundle)
        self.document = build_slides_pdf(
            pages,
            title=bundle.defense_title or "Defense slides",
            author=bundle.presenter or "unrecorded presenter",
            creation_date=bundle.generated_at,
            line_width=int(self.ctx.config_value(
                "defense_pdf_line_width", PDF_LINE_WIDTH)),
            font_size=int(self.ctx.config_value(
                "defense_pdf_font_size", PDF_FONT_SIZE)),
            leading=int(self.ctx.config_value(
                "defense_pdf_leading", PDF_LEADING)),
        )
        self.pdf_validation = validate_pdf_bytes(self.document.payload)
        if not self.pdf_validation["all_ok"]:
            failed = [key for key, value in self.pdf_validation.items()
                      if isinstance(value, bool) and not value]
            raise PDFValidationError(
                "PDF 字节级校验未通过：" + ", ".join(failed))

        written: list[_Path] = []
        written.append(store.write_bytes(ARTIFACT_MAIN, self.document.payload))
        written.append(store.write_text(ARTIFACT_MD,
                                        render_script_markdown(bundle)))
        written.append(store.write_json(
            ARTIFACT_JSON, render_deck_json(bundle, self.pdf_validation)))
        written.append(store.write_csv(
            ARTIFACT_TIMING_CSV, timing_rows(bundle),
            ("slide_id", "slide_index", "section", "section_label", "title",
             "script_units", "words_per_minute", "minutes",
             "cumulative_minutes", "page_budget_minutes",
             "within_page_budget", "within_total_budget")))
        written.append(store.write_csv(
            ARTIFACT_STRUCT_CSV, structure_rows(bundle),
            ("slide_id", "slide_index", "section", "section_label", "title",
             "topic", "bullet_total", "script_lines", "attributed_sections",
             "foreign_point_ids", "source_point_id", "single_topic",
             "is_limitation_page")))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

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
                "overall_state": bundle.overall_state,
                "defense_title": bundle.defense_title,
                "slide_total": len(bundle.slides),
                "point_total": len(bundle.points),
                "section_order": bundle.structure_metrics.get("section_order"),
                "missing_sections": bundle.structure_metrics.get(
                    "missing_sections"),
                "order_valid": bundle.structure_metrics.get("order_valid"),
                "sections_contiguous": bundle.structure_metrics.get(
                    "contiguous"),
                "section_page_counts": bundle.structure_metrics.get(
                    "section_page_counts"),
                "mixed_topic_page_total": bundle.topic_metrics.get(
                    "mixed_topic_page_total"),
                "overloaded_page_total": bundle.topic_metrics.get(
                    "overloaded_page_total"),
                "limitation_page_total": bundle.limitation_metrics.get(
                    "limitation_page_total"),
                "limitation_contiguous": bundle.limitation_metrics.get(
                    "limitation_contiguous"),
                "limitation_mixed_total": bundle.limitation_metrics.get(
                    "mixed_total"),
                "estimated_total_minutes": bundle.timing_metrics.get(
                    "estimated_total_minutes"),
                "total_budget_minutes": bundle.constraints.total_minutes,
                "page_budget_minutes": bundle.constraints.minutes_per_slide,
                "words_per_minute": bundle.constraints.words_per_minute,
                "within_budget": bundle.timing_metrics.get("within_budget"),
                "deficit_minutes": bundle.timing_metrics.get(
                    "deficit_minutes"),
                "compression_page_total": len(bundle.compression_plan),
                "compression_pages": [item["slide_id"]
                                      for item in bundle.compression_plan],
                "error_finding_total": len(bundle.error_findings()),
                "warning_finding_total": len(bundle.warning_findings()),
                "upstream_available": bool(self.upstream.get("available")),
                "upstream_path": self.upstream.get("path") or "",
                "pdf_byte_length": self.document.byte_length,
                "pdf_page_count": self.document.page_count,
                "pdf_validation_ok": bool(self.pdf_validation.get("all_ok")),
                "requires_human_confirmation": True,
                "human_gate_state": bundle.human_gate_state,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
                "fingerprint": bundle.fingerprint,
            },
            note=("答辩稿只做结构层核对与时长估算：四段式、一页一事、局限"
                  "单独成页与时长上限全部由输入材料与上游 097 产物复算得到；"
                  "不评价学术贡献、不代写研究结论、不代替作者上台答辩。"
                  "上游 097 缺失时如实记为不可用，不以任何方式推断其内容。"),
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

        recomputed = build_deck_bundle(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        report["checks"].append({
            "name": "deck_recomputed_matches",
            "ok": (recomputed.fingerprint == bundle.fingerprint
                   and recomputed.structure_metrics.get("order_valid")
                   == bundle.structure_metrics.get("order_valid")
                   and recomputed.topic_metrics.get("mixed_topic_page_total")
                   == bundle.topic_metrics.get("mixed_topic_page_total")
                   and recomputed.limitation_metrics.get(
                       "limitation_page_total")
                   == bundle.limitation_metrics.get("limitation_page_total")
                   and recomputed.timing_metrics.get(
                       "estimated_total_minutes")
                   == bundle.timing_metrics.get("estimated_total_minutes")
                   and recomputed.overall_state == bundle.overall_state),
            "detail": "从磁盘材料重新计算的答辩稿核对结论与内存结果一致",
        })

        report["checks"].append({
            "name": "pdf_bytes_valid_on_disk",
            "ok": bool(pdf_checks.get("all_ok")),
            "detail": (f"磁盘上的 PDF 字节结构校验 all_ok="
                       f"{pdf_checks.get('all_ok')}"),
        })

        offsets = pdf_object_offsets(pdf_bytes)
        offsets_ok = bool(offsets) and all(
            pdf_bytes[offset:offset + len(f"{oid} 0 obj")]
            == f"{oid} 0 obj".encode("ascii")
            for oid, offset in offsets.items())
        report["checks"].append({
            "name": "pdf_xref_offsets_point_at_objects",
            "ok": offsets_ok,
            "detail": (f"从磁盘 PDF 字节解析出 {len(offsets)} 个对象偏移，"
                       f"逐个指向对应 'N 0 obj'={offsets_ok}"),
        })

        report["checks"].append({
            "name": "pdf_page_count_equals_slide_total",
            "ok": (_as_int(pdf_checks.get("page_count_declared"), -1)
                   == len(bundle.slides)
                   and _as_int(pdf_checks.get("stream_count"), -2)
                   == len(bundle.slides)),
            "detail": (f"PDF 内声明页数 {pdf_checks.get('page_count_declared')}，"
                       f"内容流 {pdf_checks.get('stream_count')} 个，"
                       f"幻灯片 {len(bundle.slides)} 张"),
        })

        report["checks"].append({
            "name": "markdown_carries_declarations",
            "ok": (STRUCTURE_TAG in markdown and ONE_TOPIC_TAG in markdown
                   and LIMITATION_TAG in markdown and TIMING_TAG in markdown),
            "detail": "中文全文含全部机器可检索核对标记",
        })

        report["checks"].append({
            "name": "markdown_page_count_matches",
            "ok": markdown.count("### 第 ") == len(bundle.slides),
            "detail": (f"讲稿全文的逐页小节 {markdown.count('### 第 ')} 个 / "
                       f"幻灯片 {len(bundle.slides)} 张"),
        })

        try:
            timing_table = io.read_csv(self.store.resolve(ARTIFACT_TIMING_CSV))
        except (FileNotFoundError, OSError, ValueError):
            timing_table = []
        report["checks"].append({
            "name": "timing_csv_row_count_matches",
            "ok": len(timing_table) == len(bundle.slides),
            "detail": (f"时长表 {len(timing_table)} 行 / 幻灯片 "
                       f"{len(bundle.slides)} 张"),
        })

        try:
            struct_table = io.read_csv(self.store.resolve(ARTIFACT_STRUCT_CSV))
        except (FileNotFoundError, OSError, ValueError):
            struct_table = []
        report["checks"].append({
            "name": "structure_csv_row_count_matches",
            "ok": len(struct_table) == len(bundle.slides),
            "detail": (f"结构核对表 {len(struct_table)} 行 / 幻灯片 "
                       f"{len(bundle.slides)} 张"),
        })

        stored_timing = _as_mapping(payload.get("timing_metrics"))
        report["checks"].append({
            "name": "timing_metrics_match",
            "ok": (_round(_as_float(
                stored_timing.get("estimated_total_minutes"), -1.0))
                == bundle.timing_metrics.get("estimated_total_minutes")
                and _as_int(stored_timing.get("slide_total"), -1)
                == len(bundle.slides)),
            "detail": (f"产物记录估算总用时 "
                       f"{stored_timing.get('estimated_total_minutes')} 分钟，"
                       f"页数 {stored_timing.get('slide_total')}"),
        })

        report["consistent"] = all(item["ok"] for item in report["checks"])
        report["pdf_validation"] = pdf_checks
        report["overall_state"] = bundle.overall_state
        return report

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        """≥10 条基于产物内容与真实复算的断言。"""
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check(name="bundle_built", passed=False,
                          detail="答辩稿核对结果未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        structure_metrics = _as_mapping(payload.get("structure_metrics"))
        topic_metrics = _as_mapping(payload.get("topic_metrics"))
        limitation_metrics = _as_mapping(payload.get("limitation_metrics"))
        timing_metrics = _as_mapping(payload.get("timing_metrics"))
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
            name="defense_pdf_exists_and_is_pdf",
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

        # 3. PDF 结构性校验全过
        checks.append(Check(
            name="pdf_structure_validated",
            passed=bool(pdf_checks.get("all_ok")),
            detail=(f"字节级校验 all_ok={pdf_checks.get('all_ok')}，"
                    f"页数声明 {pdf_checks.get('page_count_declared')}，"
                    f"内容流 {pdf_checks.get('stream_count')} 个"),
            evidence=ARTIFACT_MAIN))

        # 4. PDF 页数 == 幻灯片张数
        checks.append(Check(
            name="pdf_page_count_equals_slide_total",
            passed=(_as_int(pdf_checks.get("page_count_declared"), -1)
                    == len(bundle.slides)
                    and _as_int(pdf_checks.get("stream_count"), -2)
                    == len(bundle.slides)
                    and len(bundle.slides) >= 1),
            detail=(f"PDF 内声明页数 {pdf_checks.get('page_count_declared')}，"
                    f"内容流 {pdf_checks.get('stream_count')} 个，"
                    f"幻灯片 {len(bundle.slides)} 张"),
            evidence=ARTIFACT_MAIN))

        # 5. 讲稿全文伴随文件存在且含全部核对标记
        checks.append(Check(
            name="companion_markdown_with_declarations",
            passed=(bool(markdown) and STRUCTURE_TAG in markdown
                    and ONE_TOPIC_TAG in markdown and LIMITATION_TAG in markdown
                    and TIMING_TAG in markdown
                    and markdown.count("### 第 ") == len(bundle.slides)),
            detail=(f"同名 .md {len(markdown)} 字符，"
                    f"逐页小节 {markdown.count('### 第 ')} 个 / 幻灯片 "
                    f"{len(bundle.slides)} 张，含全部机器标记"),
            evidence=ARTIFACT_MD))

        # 6. 结构化报告可读且含关键区块
        required_blocks = ("slides", "findings", "timings", "constraints",
                           "points", "structure_metrics", "topic_metrics",
                           "limitation_metrics", "timing_metrics",
                           "compression_plan", "upstream", "pdf_validation",
                           "disclaimers", "slide_total", "spec")
        missing_blocks = [block for block in required_blocks
                          if block not in payload]
        checks.append(Check(
            name="structured_report_complete",
            passed=(not missing_blocks and bool(payload.get("fingerprint"))),
            detail=(f"结构化报告区块 {len(required_blocks) - len(missing_blocks)}"
                    f"/{len(required_blocks)} 齐备，缺失 {missing_blocks}"),
            evidence=ARTIFACT_JSON))

        # 7. 结构四段式：四段齐全且顺序正确（重新计算）
        recomputed = build_deck_bundle(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        checks.append(Check(
            name="four_part_structure_complete_and_ordered",
            passed=(not recomputed.structure_metrics.get("missing_sections")
                    and recomputed.structure_metrics.get("order_valid") is True
                    and recomputed.structure_metrics.get("contiguous") is True
                    and list(recomputed.structure_metrics.get(
                        "section_order", [])) == list(REQUIRED_SECTIONS)
                    and _as_int(structure_metrics.get(
                        "section_present_total"), -1) == len(REQUIRED_SECTIONS)),
            detail=(f"段落顺序 "
                    f"{recomputed.structure_metrics.get('section_order')}，"
                    f"缺失 {recomputed.structure_metrics.get('missing_sections')}"
                    f"，顺序正确="
                    f"{recomputed.structure_metrics.get('order_valid')}，"
                    f"各段连续="
                    f"{recomputed.structure_metrics.get('contiguous')}"),
            evidence=ARTIFACT_STRUCT_CSV))

        # 8. 一页一事：无混页、无要点超载（重新计算）
        checks.append(Check(
            name="one_topic_per_page_holds",
            passed=(_as_int(topic_metrics.get("mixed_topic_page_total"), -1)
                    == 0
                    and _as_int(topic_metrics.get("overloaded_page_total"),
                                -1) == 0
                    and recomputed.topic_metrics.get("mixed_topic_page_total")
                    == 0
                    and recomputed.topic_metrics.get("overloaded_page_total")
                    == 0),
            detail=(f"混页 {topic_metrics.get('mixed_topic_page_total')} 页，"
                    f"要点超载 {topic_metrics.get('overloaded_page_total')} 页，"
                    f"重算混页 "
                    f"{recomputed.topic_metrics.get('mixed_topic_page_total')}"),
            evidence=ARTIFACT_STRUCT_CSV))

        # 9. 局限单独成页
        checks.append(Check(
            name="limitation_isolated_on_own_page",
            passed=(_as_int(limitation_metrics.get("limitation_page_total"),
                            -1) >= 1
                    and _as_int(limitation_metrics.get("mixed_total"), -1) == 0
                    and _as_bool(limitation_metrics.get("limitation_contiguous"),
                                 default=False) is True
                    and recomputed.limitation_metrics.get(
                        "limitation_page_total") >= 1
                    and recomputed.limitation_metrics.get("mixed_total") == 0),
            detail=(f"局限页 {limitation_metrics.get('limitation_page_total')} "
                    f"页（页号 "
                    f"{limitation_metrics.get('limitation_page_indexes')}），"
                    f"混页 {limitation_metrics.get('mixed_total')} 条，"
                    f"连续="
                    f"{limitation_metrics.get('limitation_contiguous')}"),
            evidence=ARTIFACT_STRUCT_CSV))

        # 10. 时长可控：累计用时不超过总时长上限
        checks.append(Check(
            name="estimated_time_within_total_budget",
            passed=(_as_bool(timing_metrics.get("within_budget"),
                             default=False) is True
                    and recomputed.timing_metrics.get("within_budget") is True
                    and _round(_as_float(
                        timing_metrics.get("estimated_total_minutes"), -1.0))
                    <= bundle.constraints.total_minutes + TIME_EPSILON),
            detail=(f"估算总用时 "
                    f"{timing_metrics.get('estimated_total_minutes')} 分钟，"
                    f"上限 {bundle.constraints.total_minutes} 分钟，"
                    f"在限内="
                    f"{timing_metrics.get('within_budget')}"),
            evidence=ARTIFACT_TIMING_CSV))

        # 11. 时长估算口径可复算：词数 ÷ 语速 = 分钟
        recomputed_minutes = sum(item.minutes for item in bundle.timings)
        manual_sum = sum(item.script_units
                         / float(bundle.constraints.words_per_minute)
                         for item in bundle.timings)
        checks.append(Check(
            name="time_estimate_recomputed_from_word_counts",
            passed=(_round(recomputed_minutes) == _round(
                bundle.timing_metrics.get("estimated_total_minutes", -1.0))
                and _round(recomputed_minutes) == _round(manual_sum)
                    + 0.0 or abs(recomputed_minutes - manual_sum) < 1e-3),
            detail=(f"逐页用时合计 {recomputed_minutes:.4f} 分钟；"
                    f"按词数÷语速手算 {manual_sum:.4f} 分钟；"
                    f"语速 {bundle.constraints.words_per_minute} 词/分"),
            evidence=ARTIFACT_TIMING_CSV))

        # 12. 逐页时长表与幻灯片数一致，且分钟数与内存复算一致
        try:
            timing_table = io.read_csv(self.store.resolve(ARTIFACT_TIMING_CSV))
        except (FileNotFoundError, OSError, ValueError):
            timing_table = []
        csv_minutes = 0.0
        for row in timing_table:
            try:
                csv_minutes += float(row.get("minutes", "0") or 0)
            except ValueError:
                csv_minutes += 0.0
        checks.append(Check(
            name="timing_csv_matches_recomputed_minutes",
            passed=(len(timing_table) == len(bundle.slides)
                    and len(timing_table) == len(bundle.timings)
                    and abs(csv_minutes - recomputed_minutes) < 1e-3),
            detail=(f"时长表 {len(timing_table)} 行，CSV 分钟合计 "
                    f"{csv_minutes:.4f}，复算合计 {recomputed_minutes:.4f}"),
            evidence=ARTIFACT_TIMING_CSV))

        # 13. 逐页结构核对表与幻灯片数一致，且局限页标记正确
        try:
            struct_table = io.read_csv(self.store.resolve(ARTIFACT_STRUCT_CSV))
        except (FileNotFoundError, OSError, ValueError):
            struct_table = []
        csv_limitation = sum(1 for row in struct_table
                             if row.get("is_limitation_page") == "1")
        checks.append(Check(
            name="structure_csv_matches_slide_pages",
            passed=(len(struct_table) == len(bundle.slides)
                    and csv_limitation == _as_int(
                        limitation_metrics.get("limitation_page_total"), -1)
                    and all(row.get("slide_id")
                            for row in struct_table)),
            detail=(f"结构核对表 {len(struct_table)} 行，"
                    f"其中局限页 {csv_limitation} 页"),
            evidence=ARTIFACT_STRUCT_CSV))

        # 14. 压缩方案可复算且与超限缺口一致
        compression = _as_sequence(payload.get("compression_plan"))
        if bundle.timing_metrics.get("within_budget"):
            compression_ok = len(compression) == 0
            compression_detail = "总时长在限内，无需压缩，压缩方案为空"
        else:
            saved = sum(_as_float(item.get("minutes_to_cut"))
                        for item in compression)
            compression_ok = (len(compression) >= 1
                              and saved + 1e-6 >= _as_float(
                                  bundle.timing_metrics.get(
                                      "deficit_minutes"), 0.0))
            compression_detail = (f"缺口 "
                                  f"{bundle.timing_metrics.get('deficit_minutes')}"
                                  f" 分钟，压缩方案可省 {saved:.4f} 分钟")
        checks.append(Check(
            name="compression_plan_consistent_with_deficit",
            passed=compression_ok,
            detail=compression_detail,
            evidence=ARTIFACT_TIMING_CSV))

        # 15. 上游 097 可用性如实记录
        stored_upstream = _as_mapping(payload.get("upstream"))
        upstream_available = bool(self.upstream.get("available"))
        checks.append(Check(
            name="upstream_availability_recorded_truthfully",
            passed=(upstream_available
                    == _as_bool(stored_upstream.get("available"))
                    and (upstream_available
                         or bool(_as_text(stored_upstream.get("reason"))))
                    and _as_int(stored_upstream.get("step"), -1)
                    == UPSTREAM_STEP),
            detail=(f"上游 097 可用={upstream_available}，"
                    f"产物记录的可用标记="
                    f"{_as_bool(stored_upstream.get('available'))}，"
                    f"不可用原因已登记="
                    f"{bool(_as_text(stored_upstream.get('reason')))}"),
            evidence=ARTIFACT_JSON))

        # 16. 人工确认闸门状态与登记一致
        checks.append(Check(
            name="human_confirmation_gate_state_consistent",
            passed=(bundle.human_gate_state
                    in (HUMAN_CONFIRMED, HUMAN_AWAITING)
                    and _as_text(payload.get("human_gate_state"))
                    == bundle.human_gate_state),
            detail=(f"人工确认状态 {bundle.human_gate_state}；"
                    f"确认人 {bundle.human_confirmed_by or '未登记'}"),
            evidence=ARTIFACT_JSON))

        # 17. 核验记录与内嵌自测已写出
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
                    f"核验记录登记 {_as_int(verification.get('artifact_count'), 0)}"
                    " 个产物"),
            evidence=ARTIFACT_SELFTEST))

        # 18. 磁盘复算一致
        recomputed_report = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed_report.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed_report.get('checks')))}"
                    f" 项，一致={recomputed_report.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 19. 声明与边界在产物中可检索
        checks.append(Check(
            name="scope_statements_declared_in_artifacts",
            passed=(SCOPE_STATEMENT in markdown
                    and SCOPE_STATEMENT in _as_text(
                        payload.get("scope_statement"))
                    and len(_as_text_list(payload.get("disclaimers"))) >= 5),
            detail=(f"边界声明在中文全文与结构化报告中均出现，"
                    f"声明条目 {len(_as_text_list(payload.get('disclaimers')))} 条"),
            evidence=ARTIFACT_JSON))

        # 20. 总体状态与分项结论自洽
        checks.append(Check(
            name="overall_state_consistent_with_components",
            passed=(bundle.overall_state
                    == (STATE_READY if not bundle.error_findings()
                        else STATE_NEEDS_REWORK)
                    and _as_text(payload.get("overall_state"))
                    == bundle.overall_state),
            detail=(f"产物记录的总体状态 {bundle.overall_state}；"
                    f"阻断性问题 {len(bundle.error_findings())} 条，"
                    f"提示 {len(bundle.warning_findings())} 条"),
            evidence=ARTIFACT_JSON))

        # 21. 每页都带讲稿要点（讲稿全文逐页可核）
        script_rows = [row for row in struct_table]
        pages_without_script = sum(1 for slide in bundle.slides
                                    if not slide.script)
        checks.append(Check(
            name="every_page_carries_speaker_script",
            passed=(pages_without_script == 0
                    and len(script_rows) == len(bundle.slides)
                    and all(_as_int(row.get("script_lines"), 0) >= 1
                            for row in script_rows)),
            detail=(f"无讲稿的页 {pages_without_script} 页；"
                    f"结构核对表 {len(script_rows)} 行"),
            evidence=ARTIFACT_STRUCT_CSV))

        # 22. 指纹可复算
        checks.append(Check(
            name="deck_fingerprint_recomputed_matches",
            passed=(recomputed.fingerprint == bundle.fingerprint
                    and _as_text(payload.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重新计算的指纹 {recomputed.fingerprint[:16]}…，"
                    f"产物记录 {bundle.fingerprint[:16]}…"),
            evidence=ARTIFACT_JSON))
        return checks


# ---------------------------------------------------------------------------
# 18. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 098 defense_slides：答辩 slides 准备与结构核对")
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


STEP_CLASS = Step098


if __name__ == "__main__":
    _sys.exit(main())
