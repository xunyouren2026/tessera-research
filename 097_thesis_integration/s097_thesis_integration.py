# -*- coding: utf-8 -*-
"""步骤 097/100 · thesis_integration：整合学位论文（统一叙事、补未发表章节、致谢）。

规格（唯一来源：项目根 ``steps_data.py`` 的 num=97 记录，本模块不另写一套）：
    职责  : 整合学位论文：统一叙事、补未发表章节、致谢
    输入  : 全部章节 + 094 补充
    输出  : 学位论文整合稿
    产物  : outputs/097_thesis_draft.pdf（合法 PDF 1.4，纯标准库装配）
    验收  : 统一叙事线索（不是论文拼盘）；每章回指核心问题；未发表工作如实标注
    关联  : researchkit defense.narrative（H1）

本模块把「把若干论文式章节整合成一篇学位论文」这一科研职责，转成五组
**可复算、可核对、可留痕**的判定：

    1. **回指存在性**（``build_reference_bindings``）：每一章必须至少回指一个
       已登记的核心问题；回指的核心问题编号必须能在核心问题清单里找到，
       否则该回指判定为悬空并成为阻断性问题。
    2. **叙事线索统一性**（``build_narrative_chain``）：按章序建立「章节 →
       章节」的相邻承接关系（共享核心问题 / 承接上游问题 / 关键词桥接三类
       关系），再按核心问题之间的 ``depends_on`` 依赖建立跨章的问题继承
       边；相邻关系存在缺口即判为叙事断链，并给出可复算的链完整度。
    3. **不是论文拼盘**（``detect_duplicates``）：以字符 n-gram 集合的
       Jaccard 相似度做章级近重复检测，以段落级词元 Jaccard 做重复段落
       检测；命中的章节对与段落必须去重后才允许作为学位论文稿交付。
    4. **未发表工作如实标注**（``audit_unpublished_labels``）：发表状态属于
       未发表类的章节，正文必须带可检索的未发表标注词并附未发表说明；
       两者缺一即判为「未如实标注」，同时整合稿会自动带上标注行。
    5. **致谢要素齐全性**（``audit_acknowledgements``）：致谢必须覆盖配置
       要求的全部要素（导师、合作者、经费、数据来源、家人、同门等），
       缺项逐条列出。

程序不做、也绝不伪装做的事：
    * 不替研究者写研究结论、不生成实验数据、不发明核心问题；
    * 不把「章节之间没有重复」说成「学术贡献成立」：本步只做结构层核对；
    * 不把合成自检材料当研究证据：自检产物携带 SYNTHETIC 血缘标记；
    * 不伪造上游 094 补充实验：上游缺失时如实记为不可用；
    * 不代替作者与导师签署致谢，也不代替作者承担学术不端风险。

模块自包含：除 research_agent 框架外只用标准库，可独立单跑：

    python 097_thesis_integration/s097_thesis_integration.py --self-test
    python 097_thesis_integration/s097_thesis_integration.py --selftest
    python -m research_agent run 097 --selftest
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

# 本实现文件位于步骤自己的文件夹内（097_thesis_integration/），不是 Python
# 包。加入项目根，使本文件独立运行 `--self-test` 时仍能导入框架。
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

STEP_NUM = 97
SLUG = "thesis_integration"

# 主产物名严格取自规格（PDF 产物）。
ARTIFACT_MAIN = spec_of(STEP_NUM).artifact_rel          # 097_thesis_draft.pdf
ARTIFACT_MD = "097_thesis_draft.md"                      # 同名中文全文
ARTIFACT_JSON = "097_thesis_integration.json"            # 结构化整合报告
ARTIFACT_CHAIN_JSON = "097_narrative_chain.json"         # 叙事链图
ARTIFACT_REF_CSV = "097_chapter_reference_table.csv"     # 章节回指表
ARTIFACT_DUP_CSV = "097_duplicate_findings.csv"         # 重复内容明细
ARTIFACT_SELFTEST = "097_self_test.json"                 # 内嵌自测记录
ARTIFACT_VERIFICATION = "097_verification.json"          # 核验记录

INPUT_NAME = "097_input"

# 可选上游：094 补充实验（目录型产物）。
UPSTREAM_STEP = 94

# ---------------------------------------------------------------------------
# 发表状态受控枚举
# ---------------------------------------------------------------------------

# 已经公开或形式上定稿的发表状态：不需要额外未发表标注。
PUBLISHED_STATUSES: tuple[str, ...] = (
    "published",
    "in_press",
    "accepted",
)

# 尚未公开发表的状态：必须如实标注。
UNPUBLISHED_STATUSES: tuple[str, ...] = (
    "unpublished",
    "in_preparation",
    "submitted",
)

ALLOWED_PUBLICATION_STATUSES: tuple[str, ...] = (
    PUBLISHED_STATUSES + UNPUBLISHED_STATUSES
)

PUBLICATION_STATUS_LABELS: dict[str, str] = {
    "published": "已发表",
    "in_press": "已接收待刊",
    "accepted": "已录用",
    "unpublished": "未发表",
    "in_preparation": "撰写中",
    "submitted": "已投稿未发表",
}

# ---------------------------------------------------------------------------
# 未发表标注词表（正文必须命中其一；可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

DEFAULT_UNPUBLISHED_LABEL_MARKERS: tuple[str, ...] = (
    "未发表",
    "尚未发表",
    "未公开发表",
    "UNPUBLISHED",
    "not yet published",
)

# 未发表章节在整合稿里自动附加的标注行前缀。
UNPUBLISHED_LABEL_PREFIX = "[UNPUBLISHED / 未发表工作标注]"

# ---------------------------------------------------------------------------
# 致谢必须覆盖的要素（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

DEFAULT_ACKNOWLEDGEMENT_ELEMENTS: tuple[str, ...] = (
    "supervisors",
    "advisors",
    "funding",
    "data_providers",
    "family",
    "colleagues",
)

ACKNOWLEDGEMENT_ELEMENT_LABELS: dict[str, str] = {
    "supervisors": "指导教师",
    "advisors": "合作导师/顾问",
    "funding": "经费资助",
    "data_providers": "数据与材料来源",
    "family": "家人",
    "colleagues": "同门与协作同学",
    "institutions": "依托单位",
}

# ---------------------------------------------------------------------------
# 链完整度权重（公开写明，便于复算）
# ---------------------------------------------------------------------------

WEIGHT_CHAIN_INTEGRITY = 0.45
WEIGHT_REFERENCE_RATE = 0.30
WEIGHT_UNIQUENESS = 0.25

# 相似度阈值默认值（均可被 ctx.config_value 覆盖）。
DEFAULT_KEYWORD_BRIDGE_THRESHOLD = 0.18
DEFAULT_CHAPTER_SIMILARITY_THRESHOLD = 0.35
DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD = 0.60
DEFAULT_SHINGLE_SIZE = 3

# ---------------------------------------------------------------------------
# 关系类型
# ---------------------------------------------------------------------------

RELATION_SHARED_QUESTION = "shared_question"
RELATION_INHERITS_QUESTION = "inherits_question"
RELATION_KEYWORD_BRIDGE = "keyword_bridge"
RELATION_BROKEN = "broken"

RELATION_LABELS: dict[str, str] = {
    RELATION_SHARED_QUESTION: "共享同一核心问题",
    RELATION_INHERITS_QUESTION: "承接上一章的核心问题",
    RELATION_KEYWORD_BRIDGE: "关键词桥接",
    RELATION_BROKEN: "承接关系缺失",
}

# 问题继承边（跨章，由核心问题依赖推导）。
PROBLEM_EDGE_REASON = "depends_on"

# 重复内容判定类型。
DUPLICATE_CHAPTER = "chapter_near_duplicate"
DUPLICATE_PARAGRAPH = "duplicate_paragraph"
DUPLICATE_EXACT_PARAGRAPH = "exact_duplicate_paragraph"

# ---------------------------------------------------------------------------
# 问题严重级别
# ---------------------------------------------------------------------------

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

# 阻断性问题的机器代码。
CODE_CHAPTER_WITHOUT_REFERENCE = "CHAPTER_WITHOUT_CORE_REFERENCE"
CODE_UNKNOWN_CORE_REFERENCE = "UNKNOWN_CORE_REFERENCE"
CODE_UNCOVERED_CORE_QUESTION = "UNCOVERED_CORE_QUESTION"
CODE_NARRATIVE_CHAIN_BREAK = "NARRATIVE_CHAIN_BREAK"
CODE_DUPLICATE_CONTENT = "DUPLICATE_CONTENT"
CODE_UNPUBLISHED_LABEL_MISSING = "UNPUBLISHED_LABEL_MISSING"
CODE_ACKNOWLEDGEMENT_ELEMENT_MISSING = "ACKNOWLEDGEMENT_ELEMENT_MISSING"
CODE_CHAPTER_NUMBER_GAP = "CHAPTER_NUMBER_GAP"
CODE_SUPPLEMENTARY_WITHOUT_REFERENCE = "SUPPLEMENTARY_WITHOUT_CORE_REFERENCE"
CODE_UPSTREAM_UNAVAILABLE = "UPSTREAM_SUPPLEMENT_UNAVAILABLE"
CODE_UPSTREAM_COUNT_MISMATCH = "UPSTREAM_SUPPLEMENT_COUNT_MISMATCH"

# ---------------------------------------------------------------------------
# 机器可检索标记（ASCII，便于在 PDF 字节中直接检索）
# ---------------------------------------------------------------------------

NARRATIVE_TAG = ("NARRATIVE-CHAIN: EVERY CHAPTER ADDRESSES A CORE QUESTION "
                 "AND HANDS OVER TO THE NEXT")
DUPLICATE_TAG = ("NOT-A-PAPER-SALAD: CROSS-CHAPTER DUPLICATE PARAGRAPHS "
                 "MUST BE REMOVED")
UNPUBLISHED_TAG = ("UNPUBLISHED-WORK-LABEL: UNPUBLISHED CHAPTERS CARRY A "
                   "VISIBLE LABEL")
ACKNOWLEDGEMENT_TAG = ("ACKNOWLEDGEMENT: ALL REQUIRED ELEMENTS MUST BE "
                       "PRESENT AND NON-EMPTY")
SUPPLEMENT_TAG = ("SUPPLEMENT: STEP 094 ADDITIONAL EXPERIMENTS ARE "
                  "INTEGRATED")
SYNTHETIC_STATEMENT = (
    "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE："
    "本产物由合成自检材料生成，用于验证代码路径，不构成任何研究证据。"
)
SCOPE_STATEMENT = (
    "本程序只做学位论文的**结构层整合核对**（叙事承接、核心问题回指、"
    "重复内容、未发表标注、致谢要素），不评价学术贡献本身，"
    "也不替作者与导师撰写研究结论。"
)
UPSTREAM_STATEMENT = (
    "上游 094 补充实验的可用性按实际读取情况如实记录：缺失时记为不可用，"
    "不以任何方式推断或补写其内容。"
)

# ---------------------------------------------------------------------------
# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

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
PDF_PRODUCER = "research_agent stdlib pdf14 (step097 thesis_integration)"

PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% step097 thesis integration draft; stdlib-pdf-1.4; "
               b"ascii-transliterated content; full text in companion .md\n")
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_FONT_BOLD_BODY = (b"<< /Type /Font /Subtype /Type1 "
                      b"/BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

PDF_TITLE_MARKER = "# "
PDF_SECTION_MARKER = "## "

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

WHITESPACE_RE = re.compile(r"\s+")
NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)
TOKEN_RE = re.compile("[A-Za-z0-9]+|[㐀-䶿一-鿿]")
TITLE_PUNCT_RE = re.compile(r"[\s:：.。,，;；、·•\-—–_/\\()（）\[\]【】]+")
UNICODE_TAG_RE = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
STARTXREF_RE = re.compile(rb"startxref\s+(\d+)")
TJ_PATTERN = re.compile(rb"\((?:\\.|[^()\\])*\)\s*Tj")
PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")
LINE_SPLIT_RE = re.compile(r"\n")
ASCII_MARKER_RE = re.compile(r"\[U\+[0-9A-Fa-f]{4,8}\]")

# 章节编号（形如 1、2、10 或 1.2）。
CHAPTER_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)*$")

# ---------------------------------------------------------------------------
# 数据血缘标记
# ---------------------------------------------------------------------------

DATA_ORIGIN_SELFTEST = "SYNTHETIC_SELFTEST"
DATA_ORIGIN_REAL = "RESEARCHER_INPUT"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 人工闸门状态。
HUMAN_CONFIRMED = "confirmed"
HUMAN_AWAITING = "awaiting_confirmation"

# 总体状态。
STATE_INTEGRATED = "integrated"
STATE_NEEDS_REWORK = "needs_rework"

# ---------------------------------------------------------------------------
# 1. 领域异常：区分「输入不合规」与「程序侧错误」
# ---------------------------------------------------------------------------


class ThesisSchemaError(ValueError):
    """输入材料的顶层结构不符合 schema（不是对象、缺少必需分区等）。"""


class ChapterStructureError(ValueError):
    """章节列表结构非法（编号重复、缺标题、正文为空等）。"""


class CoreQuestionError(ValueError):
    """核心问题清单结构非法（编号重复、缺陈述、依赖指向不存在的编号）。"""


class AcknowledgementError(ValueError):
    """致谢分区结构非法（类型不符等）。"""


class SupplementaryError(ValueError):
    """补充实验分区结构非法（章节编号重复、缺正文等）。"""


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
# 3. 文本规范化、相似度与指纹内核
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
    """把文本切成词元集合（拉丁词 + 单个 CJK 字，统一小写）。"""
    return {match.group(0).casefold()
            for match in TOKEN_RE.finditer(fold_unicode(value))}


def token_list(value: Any) -> list[str]:
    """把文本切成词元列表（保序，供词频统计使用）。"""
    return [match.group(0).casefold()
            for match in TOKEN_RE.finditer(fold_unicode(value))]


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


def shingle_set(value: Any, size: int = DEFAULT_SHINGLE_SIZE) -> set[str]:
    """把文本切成字符 n-gram 集合（用于章级近重复检测）。"""
    if size < 1:
        raise ValueError(f"shingle 长度必须为正整数，收到 {size}")
    text = compact_text(value)
    if not text:
        return set()
    if len(text) <= size:
        return {text}
    return {text[index:index + size] for index in
            range(len(text) - size + 1)}


def shingle_similarity(left: Any, right: Any,
                        size: int = DEFAULT_SHINGLE_SIZE) -> float:
    """两段文本的字符 n-gram Jaccard 相似度。"""
    return jaccard(shingle_set(left, size), shingle_set(right, size))


def term_frequencies(value: Any) -> dict[str, int]:
    """词频表：拉丁词按词、CJK 按单字统计。"""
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
    chunks = [chunk.strip() for chunk in PARAGRAPH_SPLIT_RE.split(text)]
    chunks = [chunk for chunk in chunks if chunk]
    if len(chunks) <= 1:
        chunks = [chunk.strip() for chunk in LINE_SPLIT_RE.split(text)
                  if chunk.strip()]
    return chunks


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


# ---------------------------------------------------------------------------
# 4. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class CoreQuestion:
    """一个已登记的核心问题。``depends_on`` 记录它所承接的上游问题编号。"""

    question_id: str = ""
    statement: str = ""
    keywords: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "statement": self.statement,
            "statement_chars": len(self.statement),
            "statement_sha256": sha256_text(self.statement),
            "keywords": list(self.keywords),
            "depends_on": list(self.depends_on),
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CoreQuestion":
        data = _as_mapping(payload)
        return cls(
            question_id=_as_text(data.get("question_id")).strip(),
            statement=normalize_space(data.get("statement")),
            keywords=_as_text_list(data.get("keywords")),
            depends_on=_as_text_list(data.get("depends_on")),
            order=_as_int(data.get("order"), 0),
        )

    def keyword_set(self) -> set[str]:
        """归一化后的关键词集合（含陈述中的词元，便于宽松桥接判定）。"""
        base = set(self.keywords)
        base |= token_set(self.statement)
        return base


@dataclass
class ThesisChapter:
    """学位论文的一章（含正文、主题关键词、回指的核心问题编号与发表状态）。"""

    chapter_id: str = ""
    number: str = ""
    title: str = ""
    body: str = ""
    keywords: list[str] = field(default_factory=list)
    addresses_question_ids: list[str] = field(default_factory=list)
    publication_status: str = "unpublished"
    unpublished_note: str = ""
    origin: str = "manuscript"
    order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_id": self.chapter_id,
            "number": self.number,
            "title": self.title,
            "body": self.body,
            "body_chars": len(self.body),
            "body_sha256": sha256_text(self.body),
            "keywords": list(self.keywords),
            "addresses_question_ids": list(self.addresses_question_ids),
            "publication_status": self.publication_status,
            "publication_status_label": PUBLICATION_STATUS_LABELS.get(
                self.publication_status, self.publication_status),
            "unpublished_note": self.unpublished_note,
            "origin": self.origin,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ThesisChapter":
        data = _as_mapping(payload)
        status = _as_text(data.get("publication_status")).strip().casefold()
        if status not in ALLOWED_PUBLICATION_STATUSES:
            status = "unpublished"
        return cls(
            chapter_id=_as_text(data.get("chapter_id")).strip(),
            number=_as_text(data.get("number")).strip(),
            title=normalize_space(data.get("title")),
            body=_as_text(data.get("body")),
            keywords=_as_text_list(data.get("keywords")),
            addresses_question_ids=_as_text_list(
                data.get("addresses_question_ids")),
            publication_status=status,
            unpublished_note=normalize_space(data.get("unpublished_note")),
            origin=_as_text(data.get("origin")).strip() or "manuscript",
            order=_as_int(data.get("order"), 0),
        )

    def keyword_set(self) -> set[str]:
        """章节主题关键词集合（含标题词元与正文高频词元）。"""
        base = set(self.keywords)
        base |= token_set(self.title)
        return base

    def body_shingles(self, size: int = DEFAULT_SHINGLE_SIZE) -> set[str]:
        """正文字符 n-gram 集合。"""
        return shingle_set(self.body, size)


@dataclass
class AcknowledgementBlock:
    """致谢分区：按要素键登记条目（字符串或字符串列表）。"""

    elements: dict[str, list[str]] = field(default_factory=dict)
    statement: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "elements": {key: list(value)
                         for key, value in sorted(self.elements.items())},
            "element_total": sum(len(value)
                                 for value in self.elements.values()),
            "statement": self.statement,
            "statement_chars": len(self.statement),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AcknowledgementBlock":
        data = _as_mapping(payload)
        raw_elements = _as_mapping(data.get("elements"))
        elements: dict[str, list[str]] = {}
        for key, value in raw_elements.items():
            elements[str(key)] = _as_text_list(value)
        return cls(
            elements=elements,
            statement=normalize_space(data.get("statement")),
        )

    def get(self, key: str) -> list[str]:
        """取某要素的条目列表（缺失时返回空列表）。"""
        return list(self.elements.get(key, []))


@dataclass
class ReferenceBinding:
    """一条「章节回指核心问题」的绑定及其核对结论。"""

    chapter_id: str = ""
    chapter_number: str = ""
    chapter_title: str = ""
    question_id: str = ""
    question_statement: str = ""
    question_found: bool = False
    chapter_has_marker: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_id": self.chapter_id,
            "chapter_number": self.chapter_number,
            "chapter_title": self.chapter_title,
            "question_id": self.question_id,
            "question_statement": self.question_statement,
            "question_found": self.question_found,
            "chapter_has_marker": self.chapter_has_marker,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceBinding":
        data = _as_mapping(payload)
        return cls(
            chapter_id=_as_text(data.get("chapter_id")),
            chapter_number=_as_text(data.get("chapter_number")),
            chapter_title=_as_text(data.get("chapter_title")),
            question_id=_as_text(data.get("question_id")),
            question_statement=_as_text(data.get("question_statement")),
            question_found=_as_bool(data.get("question_found"),
                                    default=False),
            chapter_has_marker=_as_bool(data.get("chapter_has_marker"),
                                        default=False),
            detail=_as_text(data.get("detail")),
        )


@dataclass
class ChainTransition:
    """相邻两章之间的承接关系（叙事链的一条边）。"""

    index: int = 0
    from_chapter: str = ""
    to_chapter: str = ""
    relation: str = RELATION_BROKEN
    shared_question_ids: list[str] = field(default_factory=list)
    inherited_question_ids: list[str] = field(default_factory=list)
    keyword_similarity: float = 0.0
    linked: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "from_chapter": self.from_chapter,
            "to_chapter": self.to_chapter,
            "relation": self.relation,
            "relation_label": RELATION_LABELS.get(self.relation,
                                                   self.relation),
            "shared_question_ids": list(self.shared_question_ids),
            "inherited_question_ids": list(self.inherited_question_ids),
            "keyword_similarity": _round(self.keyword_similarity),
            "linked": self.linked,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ChainTransition":
        data = _as_mapping(payload)
        return cls(
            index=_as_int(data.get("index"), 0),
            from_chapter=_as_text(data.get("from_chapter")),
            to_chapter=_as_text(data.get("to_chapter")),
            relation=_as_text(data.get("relation")) or RELATION_BROKEN,
            shared_question_ids=_as_text_list(data.get("shared_question_ids")),
            inherited_question_ids=_as_text_list(
                data.get("inherited_question_ids")),
            keyword_similarity=_as_float(data.get("keyword_similarity"), 0.0),
            linked=_as_bool(data.get("linked"), default=False),
            detail=_as_text(data.get("detail")),
        )


@dataclass
class ProblemEdge:
    """跨章的问题继承边：前章回答的问题被后章所承接。"""

    from_chapter: str = ""
    to_chapter: str = ""
    question_id: str = ""
    depends_on_id: str = ""
    reason: str = PROBLEM_EDGE_REASON

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_chapter": self.from_chapter,
            "to_chapter": self.to_chapter,
            "question_id": self.question_id,
            "depends_on_id": self.depends_on_id,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProblemEdge":
        data = _as_mapping(payload)
        return cls(
            from_chapter=_as_text(data.get("from_chapter")),
            to_chapter=_as_text(data.get("to_chapter")),
            question_id=_as_text(data.get("question_id")),
            depends_on_id=_as_text(data.get("depends_on_id")),
            reason=_as_text(data.get("reason")) or PROBLEM_EDGE_REASON,
        )


@dataclass
class DuplicateFinding:
    """一条跨章重复内容命中记录。"""

    finding_id: str = ""
    kind: str = DUPLICATE_PARAGRAPH
    left_chapter: str = ""
    right_chapter: str = ""
    similarity: float = 0.0
    left_locator: str = ""
    right_locator: str = ""
    excerpt: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "kind": self.kind,
            "left_chapter": self.left_chapter,
            "right_chapter": self.right_chapter,
            "similarity": _round(self.similarity),
            "left_locator": self.left_locator,
            "right_locator": self.right_locator,
            "excerpt": self.excerpt,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DuplicateFinding":
        data = _as_mapping(payload)
        return cls(
            finding_id=_as_text(data.get("finding_id")),
            kind=_as_text(data.get("kind")) or DUPLICATE_PARAGRAPH,
            left_chapter=_as_text(data.get("left_chapter")),
            right_chapter=_as_text(data.get("right_chapter")),
            similarity=_as_float(data.get("similarity"), 0.0),
            left_locator=_as_text(data.get("left_locator")),
            right_locator=_as_text(data.get("right_locator")),
            excerpt=_as_text(data.get("excerpt")),
            detail=_as_text(data.get("detail")),
        )


@dataclass
class Issue:
    """整合过程中发现的一条问题（error 级为阻断项）。"""

    code: str = ""
    severity: str = SEVERITY_WARNING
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
    def from_dict(cls, payload: Mapping[str, Any]) -> "Issue":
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


# ---------------------------------------------------------------------------
# 5. 输入解析：把整合材料结构化为数据模型
# ---------------------------------------------------------------------------


def parse_core_questions(raw: Any) -> list[CoreQuestion]:
    """解析核心问题清单；编号重复、缺陈述、依赖悬空一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise CoreQuestionError("核心问题清单为空，无法做每章回指核对")
    questions: list[CoreQuestion] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise CoreQuestionError(
                f"第 {index + 1} 个核心问题不是对象"
                f"（收到 {type(item).__name__}）")
        question = CoreQuestion.from_dict(item)
        question.order = index + 1
        if not question.question_id:
            raise CoreQuestionError(f"第 {index + 1} 个核心问题缺少 question_id")
        if question.question_id in seen:
            raise CoreQuestionError(
                f"核心问题编号重复：{question.question_id}")
        if not question.statement:
            raise CoreQuestionError(
                f"核心问题 {question.question_id} 缺少 statement")
        seen.add(question.question_id)
        questions.append(question)
    for question in questions:
        for dependency in question.depends_on:
            if dependency not in seen:
                raise CoreQuestionError(
                    f"核心问题 {question.question_id} 依赖的 "
                    f"{dependency} 不在核心问题清单中")
    return questions


def parse_chapters(raw: Any, *, origin: str = "manuscript") -> list[ThesisChapter]:
    """解析章节列表；编号重复、缺标题、正文为空一律抛错。"""
    items = _as_sequence(raw)
    if not items:
        raise ChapterStructureError("章节列表为空，无法整合学位论文")
    chapters: list[ThesisChapter] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ChapterStructureError(
                f"第 {index + 1} 个章节不是对象（收到 {type(item).__name__}）")
        chapter = ThesisChapter.from_dict(item)
        chapter.origin = origin
        chapter.order = index + 1
        if not chapter.chapter_id:
            raise ChapterStructureError(f"第 {index + 1} 个章节缺少 chapter_id")
        if chapter.chapter_id in seen:
            raise ChapterStructureError(f"章节编号重复：{chapter.chapter_id}")
        if not chapter.title:
            raise ChapterStructureError(
                f"章节 {chapter.chapter_id} 缺少 title")
        if not chapter.body.strip():
            raise ChapterStructureError(f"章节 {chapter.chapter_id} 正文为空")
        seen.add(chapter.chapter_id)
        chapters.append(chapter)
    return chapters


def parse_acknowledgements(raw: Any) -> AcknowledgementBlock:
    """解析致谢分区；类型不符一律抛错。

    支持两种登记形态：``{"elements": {...}, "statement": "..."}``（嵌套）与
    ``{"supervisors": [...], ...}``（平铺）。
    """
    if raw is None:
        return AcknowledgementBlock()
    if not isinstance(raw, Mapping):
        raise AcknowledgementError(
            f"致谢分区必须是对象，收到 {type(raw).__name__}")
    data = _as_mapping(raw)
    nested = _as_mapping(data.get("elements"))
    source = nested if nested else {
        key: value for key, value in data.items() if key != "statement"}
    elements: dict[str, list[str]] = {}
    for key, value in source.items():
        if isinstance(value, (str, list, tuple)):
            elements[str(key)] = _as_text_list(value)
        else:
            raise AcknowledgementError(
                f"致谢要素 {key} 必须是字符串或字符串列表，"
                f"收到 {type(value).__name__}")
    return AcknowledgementBlock(
        elements=elements,
        statement=normalize_space(data.get("statement")))


def parse_supplementary(raw: Any) -> tuple[list[ThesisChapter], dict[str, Any]]:
    """解析 094 补充实验分区；返回 (章节列表, 原始登记信息)。"""
    data = _as_mapping(raw)
    if not data:
        return [], {"present": False,
                    "source_step": UPSTREAM_STEP,
                    "reason": "输入未登记补充实验分区"}
    sections_raw = data.get("sections")
    sections: list[ThesisChapter] = []
    if sections_raw is not None:
        sections = parse_chapters(sections_raw, origin="supplementary")
    notes = _as_text_list(data.get("notes"))
    meta = {
        "present": True,
        "source_step": _as_int(data.get("source_step"), UPSTREAM_STEP),
        "section_total": len(sections),
        "notes": notes,
        "declared_closure_total": _as_int(data.get("declared_closure_total"), 0),
    }
    return sections, meta


def parse_input(payload: Any) -> dict[str, Any]:
    """把整份输入解析为各部分模型，缺字段立即抛错。"""
    if not isinstance(payload, Mapping):
        raise ThesisSchemaError(
            f"输入必须是 JSON 对象，收到 {type(payload).__name__}")
    data = {str(key): value for key, value in payload.items()}
    questions = parse_core_questions(data.get("core_questions"))
    chapters = parse_chapters(data.get("chapters"), origin="manuscript")
    supplementary_sections, supplementary_meta = parse_supplementary(
        data.get("supplementary"))
    acknowledgements = parse_acknowledgements(data.get("acknowledgements"))
    human = _as_mapping(data.get("human_confirmation"))
    return {
        "raw": data,
        "synthetic": _as_bool(data.get("synthetic"), default=False),
        "notice": _as_text(data.get("notice")).strip(),
        "evidence_origin": _as_text(data.get("evidence_origin")).strip(),
        "thesis_title": normalize_space(
            _as_mapping(data.get("thesis")).get("title")),
        "candidate": normalize_space(
            _as_mapping(data.get("thesis")).get("candidate")),
        "core_questions": questions,
        "chapters": chapters,
        "supplementary_sections": supplementary_sections,
        "supplementary_meta": supplementary_meta,
        "acknowledgements": acknowledgements,
        "human_confirmed_by": normalize_space(human.get("confirmed_by")),
        "human_confirmed_at": _as_text(human.get("confirmed_at")).strip(),
        "human_note": normalize_space(human.get("note")),
    }


# ---------------------------------------------------------------------------
# 6. 核心算法一：核心问题回指存在性核对
# ---------------------------------------------------------------------------


def build_reference_bindings(chapters: Sequence[ThesisChapter],
                             questions: Sequence[CoreQuestion]
                             ) -> list[ReferenceBinding]:
    """把每章的 ``addresses_question_ids`` 展开为逐条回指绑定。

    * 回指的核心问题编号必须在核心问题清单里存在（否则 question_found=False，
      即悬空回指）；
    * ``chapter_has_marker`` 记录该问题编号是否在章节正文中被显式提及，
      用于判断「回指」是正文里的可追溯引用还是仅在清单里挂了个号。
    """
    registry = {question.question_id: question for question in questions}
    bindings: list[ReferenceBinding] = []
    for chapter in chapters:
        for question_id in chapter.addresses_question_ids:
            question = registry.get(question_id)
            found = question is not None
            marker = bool(question_id) and (
                compact_text(question_id) in compact_text(chapter.body)
                or (found and question is not None
                    and compact_text(question.statement)
                    in compact_text(chapter.body)))
            if not found:
                detail = (f"章节 {chapter.chapter_id} 回指的核心问题 "
                          f"{question_id} 不在核心问题清单中")
            elif marker:
                detail = (f"章节 {chapter.chapter_id} 在正文中显式回指了核心问题 "
                          f"{question_id}")
            else:
                detail = (f"章节 {chapter.chapter_id} 登记回指核心问题 "
                          f"{question_id}，但正文未出现该编号或对应陈述")
            bindings.append(ReferenceBinding(
                chapter_id=chapter.chapter_id,
                chapter_number=chapter.number,
                chapter_title=chapter.title,
                question_id=question_id,
                question_statement=question.statement if found else "",
                question_found=found,
                chapter_has_marker=marker,
                detail=detail,
            ))
    return bindings


def check_chapter_reference_coverage(
        chapters: Sequence[ThesisChapter],
        questions: Sequence[CoreQuestion],
        bindings: Sequence[ReferenceBinding]
) -> tuple[list[Issue], dict[str, Any]]:
    """核对「每章回指核心问题」：缺回指、悬空回指都是阻断性问题。"""
    issues: list[Issue] = []
    by_chapter: dict[str, list[ReferenceBinding]] = {}
    for binding in bindings:
        by_chapter.setdefault(binding.chapter_id, []).append(binding)

    referenced_ids: set[str] = set()
    for chapter in chapters:
        chapter_bindings = by_chapter.get(chapter.chapter_id, [])
        if not chapter_bindings:
            issues.append(Issue(
                code=CODE_CHAPTER_WITHOUT_REFERENCE,
                severity=SEVERITY_ERROR,
                subject=chapter.chapter_id,
                detail=(f"章节「{chapter.title}」没有回指任何已登记的核心问题，"
                        "学位论文要求每章都能回指到核心问题"),
                evidence=ARTIFACT_REF_CSV))
            continue
        for binding in chapter_bindings:
            if not binding.question_found:
                issues.append(Issue(
                    code=CODE_UNKNOWN_CORE_REFERENCE,
                    severity=SEVERITY_ERROR,
                    subject=chapter.chapter_id,
                    detail=binding.detail,
                    evidence=ARTIFACT_REF_CSV))
            else:
                referenced_ids.add(binding.question_id)

    uncovered = [question.question_id for question in questions
                 if question.question_id not in referenced_ids]
    for question_id in uncovered:
        issues.append(Issue(
            code=CODE_UNCOVERED_CORE_QUESTION,
            severity=SEVERITY_WARNING,
            subject=question_id,
            detail=(f"核心问题 {question_id} 没有被任何章节回指，"
                    "请确认它是否属于本文的核心问题"),
            evidence=ARTIFACT_CHAIN_JSON))

    chapters_with_reference = sum(
        1 for chapter in chapters if by_chapter.get(chapter.chapter_id))
    metrics = {
        "chapter_total": len(chapters),
        "chapter_with_reference_total": chapters_with_reference,
        "reference_rate": _round(
            chapters_with_reference / len(chapters) if chapters else 0.0),
        "binding_total": len(bindings),
        "resolved_binding_total": sum(1 for item in bindings
                                      if item.question_found),
        "dangling_binding_total": sum(1 for item in bindings
                                      if not item.question_found),
        "marker_binding_total": sum(1 for item in bindings
                                    if item.chapter_has_marker),
        "core_question_total": len(questions),
        "covered_question_total": len(referenced_ids),
        "uncovered_question_ids": uncovered,
    }
    return issues, metrics


# ---------------------------------------------------------------------------
# 7. 核心算法二：叙事线索统一性（章节问题承接关系图）
# ---------------------------------------------------------------------------


def build_narrative_chain(chapters: Sequence[ThesisChapter],
                           questions: Sequence[CoreQuestion],
                           *, keyword_threshold: float
                           = DEFAULT_KEYWORD_BRIDGE_THRESHOLD
                           ) -> tuple[list[ChainTransition], list[ProblemEdge]]:
    """构建相邻章承接关系与跨章问题继承边。

    相邻两章的承接关系按以下优先级判定（先强后弱）：

        1. ``shared_question``：两章回指了同一个核心问题；
        2. ``inherits_question``：后章回指的问题在依赖关系上承接了前章
           回指的问题（``depends_on`` 命中）；
        3. ``keyword_bridge``：两章主题关键词的 Jaccard 相似度不低于阈值；
        4. ``broken``：以上都不成立 —— 叙事链在此断开。

    跨章的 ``ProblemEdge`` 则对任意 (前章, 后章) 对，考察后章回指的问题
    是否依赖前章回指过的问题，形成可追溯的问题继承图。
    """
    registry = {question.question_id: question for question in questions}
    order = list(chapters)

    transitions: list[ChainTransition] = []
    for index in range(len(order) - 1):
        left, right = order[index], order[index + 1]
        shared = [question_id
                  for question_id in left.addresses_question_ids
                  if question_id in right.addresses_question_ids
                  and question_id in registry]
        inherited: list[str] = []
        for question_id in right.addresses_question_ids:
            question = registry.get(question_id)
            if question is None:
                continue
            for dependency in question.depends_on:
                if dependency in left.addresses_question_ids \
                        and dependency in registry:
                    inherited.append(question_id)
                    break
        keyword_similarity = jaccard(left.keyword_set(), right.keyword_set())
        if shared:
            relation = RELATION_SHARED_QUESTION
        elif inherited:
            relation = RELATION_INHERITS_QUESTION
        elif keyword_similarity >= keyword_threshold:
            relation = RELATION_KEYWORD_BRIDGE
        else:
            relation = RELATION_BROKEN
        linked = relation != RELATION_BROKEN
        if relation == RELATION_BROKEN:
            detail = (f"章节「{left.title}」与「{right.title}」之间"
                      f"既没有共享核心问题，也没有问题依赖承接，"
                      f"关键词相似度 {keyword_similarity:.4f} "
                      f"低于阈值 {keyword_threshold:.4f}：叙事链在此断开")
        else:
            detail = (f"章节「{left.title}」→「{right.title}」的承接关系为"
                      f"{RELATION_LABELS.get(relation, relation)}"
                      f"（关键词相似度 {keyword_similarity:.4f}）")
        transitions.append(ChainTransition(
            index=index + 1,
            from_chapter=left.chapter_id,
            to_chapter=right.chapter_id,
            relation=relation,
            shared_question_ids=shared,
            inherited_question_ids=inherited,
            keyword_similarity=keyword_similarity,
            linked=linked,
            detail=detail,
        ))

    problem_edges: list[ProblemEdge] = []
    for left_index, left in enumerate(order):
        for right in order[left_index + 1:]:
            for question_id in right.addresses_question_ids:
                question = registry.get(question_id)
                if question is None:
                    continue
                for dependency in question.depends_on:
                    if dependency in left.addresses_question_ids \
                            and dependency in registry:
                        problem_edges.append(ProblemEdge(
                            from_chapter=left.chapter_id,
                            to_chapter=right.chapter_id,
                            question_id=question_id,
                            depends_on_id=dependency,
                        ))
                        break
    return transitions, problem_edges


def check_narrative_chain(transitions: Sequence[ChainTransition],
                          problem_edges: Sequence[ProblemEdge],
                          *, chapter_total: int
                          ) -> tuple[list[Issue], dict[str, Any]]:
    """核对叙事链：存在断链即产生阻断性问题。"""
    issues: list[Issue] = []
    breaks = [item for item in transitions if not item.linked]
    for item in breaks:
        issues.append(Issue(
            code=CODE_NARRATIVE_CHAIN_BREAK,
            severity=SEVERITY_ERROR,
            subject=f"{item.from_chapter}->{item.to_chapter}",
            detail=item.detail,
            evidence=ARTIFACT_CHAIN_JSON))
    transition_total = len(transitions)
    linked_total = sum(1 for item in transitions if item.linked)
    similarity_values = [item.keyword_similarity for item in transitions]
    metrics = {
        "transition_total": transition_total,
        "linked_transition_total": linked_total,
        "break_total": len(breaks),
        "break_pairs": [f"{item.from_chapter}->{item.to_chapter}"
                         for item in breaks],
        "chain_integrity": _round(
            linked_total / transition_total if transition_total else 1.0),
        "problem_edge_total": len(problem_edges),
        "problem_edge_pairs": sorted({
            (item.from_chapter, item.to_chapter) for item in problem_edges}),
        "relation_counts": _relation_counts(transitions),
        "keyword_similarity_mean": _round(_mean(similarity_values)),
        "keyword_similarity_std": _round(_sample_std(similarity_values)),
        "keyword_similarity_p50": _round(
            _percentile(sorted(similarity_values), 0.5)),
        "keyword_similarity_max": _round(
            max(similarity_values) if similarity_values else 0.0),
        "chapter_total": chapter_total,
    }
    return issues, metrics


def _relation_counts(transitions: Sequence[ChainTransition]
                     ) -> dict[str, int]:
    """统计各承接关系的出现次数（固定键序，便于复算比对）。"""
    counts = {relation: 0 for relation in
              (RELATION_SHARED_QUESTION, RELATION_INHERITS_QUESTION,
               RELATION_KEYWORD_BRIDGE, RELATION_BROKEN)}
    for item in transitions:
        counts[item.relation] = counts.get(item.relation, 0) + 1
    return counts


def compute_narrative_score(reference_rate: float, chain_integrity: float,
                             uniqueness: float) -> float:
    """叙事统一度综合分（权重公开：0.45 链完整度 + 0.30 回指率 + 0.25 唯一性）。"""
    return _round(
        WEIGHT_CHAIN_INTEGRITY * float(chain_integrity)
        + WEIGHT_REFERENCE_RATE * float(reference_rate)
        + WEIGHT_UNIQUENESS * float(uniqueness))


# ---------------------------------------------------------------------------
# 8. 核心算法三：重复内容检测（识别「论文拼盘」）
# ---------------------------------------------------------------------------


def detect_duplicates(chapters: Sequence[ThesisChapter], *,
                      chapter_threshold: float
                      = DEFAULT_CHAPTER_SIMILARITY_THRESHOLD,
                      paragraph_threshold: float
                      = DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD,
                      shingle_size: int = DEFAULT_SHINGLE_SIZE
                      ) -> tuple[list[DuplicateFinding], dict[str, Any]]:
    """检测跨章重复内容。

    * 章级：以正文字符 n-gram 的 Jaccard 相似度判定「近重复章节」；
    * 段级：以段落词元集合的包含度判定「重复段落」（并另记完全相同段）。

    命中的重复段落必须去重后才允许作为学位论文稿交付，因此每条命中都
    是阻断性问题。
    """
    findings: list[DuplicateFinding] = []
    counter = 0
    pair_similarities: list[float] = []
    pair_total = 0
    for i in range(len(chapters)):
        for j in range(i + 1, len(chapters)):
            left, right = chapters[i], chapters[j]
            pair_total += 1
            similarity = shingle_similarity(left.body, right.body, shingle_size)
            pair_similarities.append(similarity)
            if similarity >= chapter_threshold:
                counter += 1
                findings.append(DuplicateFinding(
                    finding_id=f"DUP-C-{counter:03d}",
                    kind=DUPLICATE_CHAPTER,
                    left_chapter=left.chapter_id,
                    right_chapter=right.chapter_id,
                    similarity=similarity,
                    left_locator=f"{left.chapter_id}#whole-body",
                    right_locator=f"{right.chapter_id}#whole-body",
                    excerpt=normalize_space(left.body)[:120],
                    detail=(f"章节「{left.title}」与「{right.title}」的正文相似度 "
                            f"{similarity:.4f} 不低于章级阈值 "
                            f"{chapter_threshold:.4f}，疑似同一篇论文被拼装进"
                            "学位论文"),
                ))

    paragraph_index: dict[str, list[tuple[str, int, str, set[str]]]] = {}
    for chapter in chapters:
        entries: list[tuple[str, int, str, set[str]]] = []
        for index, paragraph in enumerate(split_paragraphs(chapter.body)):
            entries.append((chapter.chapter_id, index + 1, paragraph,
                            token_set(paragraph)))
        paragraph_index[chapter.chapter_id] = entries

    for i in range(len(chapters)):
        for j in range(i + 1, len(chapters)):
            left_id, right_id = chapters[i].chapter_id, chapters[j].chapter_id
            for left_loc, left_no, left_text, left_tokens in \
                    paragraph_index.get(left_id, []):
                for right_loc, right_no, right_text, right_tokens in \
                        paragraph_index.get(right_id, []):
                    if not left_tokens or not right_tokens:
                        continue
                    exact = compact_text(left_text) == compact_text(right_text)
                    if not exact:
                        score = containment(left_tokens, right_tokens)
                        if score < paragraph_threshold:
                            continue
                        kind = DUPLICATE_PARAGRAPH
                    else:
                        score = 1.0
                        kind = DUPLICATE_EXACT_PARAGRAPH
                    counter += 1
                    findings.append(DuplicateFinding(
                        finding_id=f"DUP-P-{counter:03d}",
                        kind=kind,
                        left_chapter=left_id,
                        right_chapter=right_id,
                        similarity=score,
                        left_locator=f"{left_id}#p{left_no}",
                        right_locator=f"{right_id}#p{right_no}",
                        excerpt=normalize_space(left_text)[:120],
                        detail=(f"段落重复命中：{left_id} 第 {left_no} 段与 "
                                f"{right_id} 第 {right_no} 段相似度 "
                                f"{score:.4f}，需去重后再合稿"),
                    ))

    chapter_pairs_total = pair_total
    chapter_pairs_flagged = sum(1 for item in findings
                                if item.kind == DUPLICATE_CHAPTER)
    paragraph_hits = sum(1 for item in findings
                         if item.kind in (DUPLICATE_PARAGRAPH,
                                          DUPLICATE_EXACT_PARAGRAPH))
    metrics = {
        "chapter_pair_total": chapter_pairs_total,
        "chapter_pair_flagged": chapter_pairs_flagged,
        "chapter_similarity_mean": _round(_mean(pair_similarities)),
        "chapter_similarity_max": _round(
            max(pair_similarities) if pair_similarities else 0.0),
        "chapter_similarity_p50": _round(
            _percentile(sorted(pair_similarities), 0.5)),
        "paragraph_hit_total": paragraph_hits,
        "duplicate_finding_total": len(findings),
        "uniqueness": _round(
            1.0 - (chapter_pairs_flagged / chapter_pairs_total)
            if chapter_pairs_total else 1.0),
        "chapter_threshold": chapter_threshold,
        "paragraph_threshold": paragraph_threshold,
        "shingle_size": shingle_size,
    }
    return findings, metrics


def check_duplicate_content(findings: Sequence[DuplicateFinding]
                             ) -> list[Issue]:
    """把重复内容命中转为阻断性问题。"""
    issues: list[Issue] = []
    for item in findings:
        issues.append(Issue(
            code=CODE_DUPLICATE_CONTENT,
            severity=SEVERITY_ERROR,
            subject=item.finding_id,
            detail=item.detail,
            evidence=ARTIFACT_DUP_CSV))
    return issues


# ---------------------------------------------------------------------------
# 9. 核心算法四：未发表工作如实标注核对
# ---------------------------------------------------------------------------


def audit_unpublished_labels(chapters: Sequence[ThesisChapter], *,
                             markers: Sequence[str] = DEFAULT_UNPUBLISHED_LABEL_MARKERS
                             ) -> tuple[list[Issue], dict[str, Any]]:
    """核对未发表章节是否如实标注。

    未发表类章节（``unpublished`` / ``in_preparation`` / ``submitted``）必须
    同时满足两个条件：

        1. 正文中出现至少一个未发表标注词（可检索、可被审阅者一眼看到）；
        2. 登记了未发表说明（``unpublished_note``），说明其未公开的原因或
           状态。

    缺任一条即判为「未如实标注」，产生阻断性问题。
    """
    issues: list[Issue] = []
    unpublished_total = 0
    labelled_total = 0
    rows: list[dict[str, Any]] = []
    for chapter in chapters:
        if chapter.publication_status not in UNPUBLISHED_STATUSES:
            continue
        unpublished_total += 1
        hits = contains_any_marker(chapter.body, markers)
        has_note = bool(chapter.unpublished_note)
        if hits and has_note:
            labelled_total += 1
        else:
            missing: list[str] = []
            if not hits:
                missing.append("正文缺少未发表标注词")
            if not has_note:
                missing.append("缺少未发表说明 unpublished_note")
            issues.append(Issue(
                code=CODE_UNPUBLISHED_LABEL_MISSING,
                severity=SEVERITY_ERROR,
                subject=chapter.chapter_id,
                detail=(f"章节「{chapter.title}」的发表状态为 "
                        f"{PUBLICATION_STATUS_LABELS.get(chapter.publication_status, chapter.publication_status)}，"
                        f"但{'、'.join(missing)}，未发表工作未如实标注"),
                evidence=ARTIFACT_MD))
        rows.append({
            "chapter_id": chapter.chapter_id,
            "title": chapter.title,
            "publication_status": chapter.publication_status,
            "label_markers": hits,
            "has_unpublished_note": has_note,
        })
    metrics = {
        "unpublished_chapter_total": unpublished_total,
        "labelled_chapter_total": labelled_total,
        "unlabelled_chapter_total": unpublished_total - labelled_total,
        "label_marker_vocabulary": list(markers),
        "label_rows": rows,
    }
    return issues, metrics


# ---------------------------------------------------------------------------
# 10. 核心算法五：致谢要素齐全性核对
# ---------------------------------------------------------------------------


def audit_acknowledgements(block: AcknowledgementBlock, *,
                            required: Sequence[str]
                            = DEFAULT_ACKNOWLEDGEMENT_ELEMENTS
                            ) -> tuple[list[Issue], dict[str, Any]]:
    """核对致谢要素：必需要素缺失或为空即判为不齐备。"""
    issues: list[Issue] = []
    present: list[str] = []
    missing: list[str] = []
    rows: list[dict[str, Any]] = []
    for element in required:
        entries = block.get(element)
        if entries:
            present.append(element)
        else:
            missing.append(element)
            issues.append(Issue(
                code=CODE_ACKNOWLEDGEMENT_ELEMENT_MISSING,
                severity=SEVERITY_ERROR,
                subject=element,
                detail=(f"致谢缺少必需要素"
                        f"「{ACKNOWLEDGEMENT_ELEMENT_LABELS.get(element, element)}」"),
                evidence=ARTIFACT_MD))
        rows.append({
            "element": element,
            "label": ACKNOWLEDGEMENT_ELEMENT_LABELS.get(element, element),
            "entry_total": len(entries),
            "entries": entries,
            "present": bool(entries),
        })
    extra = sorted(set(block.elements) - set(required))
    metrics = {
        "required_total": len(required),
        "present_total": len(present),
        "missing_total": len(missing),
        "missing_elements": missing,
        "present_elements": present,
        "extra_elements": extra,
        "element_rows": rows,
        "completeness": _round(
            len(present) / len(required) if required else 1.0),
    }
    return issues, metrics


def check_chapter_numbering(chapters: Sequence[ThesisChapter]
                             ) -> list[Issue]:
    """核对章节编号是否连续（缺号会让回指表出现空洞）。"""
    issues: list[Issue] = []
    numbers: list[int] = []
    for chapter in chapters:
        text = chapter.number.strip()
        if not text:
            continue
        if not CHAPTER_NUMBER_RE.match(text):
            continue
        numbers.append(int(text.split(".")[0]))
    if not numbers:
        return issues
    expected = list(range(min(numbers), min(numbers) + len(numbers)))
    missing = sorted(set(expected) - set(numbers))
    for number in missing:
        issues.append(Issue(
            code=CODE_CHAPTER_NUMBER_GAP,
            severity=SEVERITY_WARNING,
            subject=str(number),
            detail=(f"章号序列缺少第 {number} 章，"
                    "学位论文目录会出现跳号"),
            evidence=ARTIFACT_REF_CSV))
    return issues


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


def split_pdf_line(text: Any, width: int) -> list[str]:
    """把一行文本折成若干 ASCII 行，切分点不落在 ``[U+XXXX]`` 标记中间。

    做法：先把整行转写成 ASCII（可能含 ``[U+XXXX]`` 标记），再按空白切词；
    过长的词按标记边界硬切。
    """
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
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("D:%Y%m%d%H%M%SZ")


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
        raise PDFBuildError("学位论文整合稿逻辑行为空，拒绝生成空壳 PDF")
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
        f"/Creator (Step097-ThesisIntegration) "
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
# 12. 整合结果装配
# ---------------------------------------------------------------------------


@dataclass
class IntegrationBundle:
    """整合计算的完整结果集合（全部由输入与上游产物推出）。"""

    questions: list[CoreQuestion] = field(default_factory=list)
    chapters: list[ThesisChapter] = field(default_factory=list)
    supplementary_sections: list[ThesisChapter] = field(default_factory=list)
    bindings: list[ReferenceBinding] = field(default_factory=list)
    transitions: list[ChainTransition] = field(default_factory=list)
    problem_edges: list[ProblemEdge] = field(default_factory=list)
    duplicates: list[DuplicateFinding] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    acknowledgements: AcknowledgementBlock = field(default_factory=
                                                   AcknowledgementBlock)
    reference_metrics: dict[str, Any] = field(default_factory=dict)
    chain_metrics: dict[str, Any] = field(default_factory=dict)
    duplicate_metrics: dict[str, Any] = field(default_factory=dict)
    unpublished_metrics: dict[str, Any] = field(default_factory=dict)
    acknowledgement_metrics: dict[str, Any] = field(default_factory=dict)
    supplementary_meta: dict[str, Any] = field(default_factory=dict)
    upstream: dict[str, Any] = field(default_factory=dict)
    narrative_score: float = 0.0
    overall_state: str = STATE_NEEDS_REWORK
    generated_at: str = ""
    mode: str = "real"
    data_origin: str = DATA_ORIGIN_REAL
    thesis_title: str = ""
    candidate: str = ""
    fingerprint: str = ""
    human_gate_state: str = HUMAN_AWAITING
    human_confirmed_by: str = ""
    human_confirmed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "core_questions": [item.to_dict() for item in self.questions],
            "chapters": [item.to_dict() for item in self.chapters],
            "supplementary_sections": [item.to_dict()
                                       for item in self.supplementary_sections],
            "reference_bindings": [item.to_dict() for item in self.bindings],
            "chain_transitions": [item.to_dict() for item in self.transitions],
            "problem_edges": [item.to_dict() for item in self.problem_edges],
            "duplicate_findings": [item.to_dict() for item in self.duplicates],
            "issues": [item.to_dict() for item in self.issues],
            "acknowledgements": self.acknowledgements.to_dict(),
            "reference_metrics": dict(self.reference_metrics),
            "chain_metrics": dict(self.chain_metrics),
            "duplicate_metrics": dict(self.duplicate_metrics),
            "unpublished_metrics": dict(self.unpublished_metrics),
            "acknowledgement_metrics": dict(self.acknowledgement_metrics),
            "supplementary_meta": dict(self.supplementary_meta),
            "upstream": dict(self.upstream),
            "narrative_score": self.narrative_score,
            "overall_state": self.overall_state,
            "generated_at": self.generated_at,
            "mode": self.mode,
            "data_origin": self.data_origin,
            "thesis_title": self.thesis_title,
            "candidate": self.candidate,
            "fingerprint": self.fingerprint,
            "human_gate_state": self.human_gate_state,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrationBundle":
        data = _as_mapping(payload)
        return cls(
            questions=[CoreQuestion.from_dict(item) for item
                       in _as_sequence(data.get("core_questions"))],
            chapters=[ThesisChapter.from_dict(item) for item
                      in _as_sequence(data.get("chapters"))],
            supplementary_sections=[
                ThesisChapter.from_dict(item) for item
                in _as_sequence(data.get("supplementary_sections"))],
            bindings=[ReferenceBinding.from_dict(item) for item
                      in _as_sequence(data.get("reference_bindings"))],
            transitions=[ChainTransition.from_dict(item) for item
                         in _as_sequence(data.get("chain_transitions"))],
            problem_edges=[ProblemEdge.from_dict(item) for item
                           in _as_sequence(data.get("problem_edges"))],
            duplicates=[DuplicateFinding.from_dict(item) for item
                        in _as_sequence(data.get("duplicate_findings"))],
            issues=[Issue.from_dict(item) for item
                    in _as_sequence(data.get("issues"))],
            acknowledgements=AcknowledgementBlock.from_dict(
                _as_mapping(data.get("acknowledgements"))),
            reference_metrics=dict(_as_mapping(
                data.get("reference_metrics"))),
            chain_metrics=dict(_as_mapping(data.get("chain_metrics"))),
            duplicate_metrics=dict(_as_mapping(
                data.get("duplicate_metrics"))),
            unpublished_metrics=dict(_as_mapping(
                data.get("unpublished_metrics"))),
            acknowledgement_metrics=dict(_as_mapping(
                data.get("acknowledgement_metrics"))),
            supplementary_meta=dict(_as_mapping(
                data.get("supplementary_meta"))),
            upstream=dict(_as_mapping(data.get("upstream"))),
            narrative_score=_as_float(data.get("narrative_score"), 0.0),
            overall_state=_as_text(data.get("overall_state"))
            or STATE_NEEDS_REWORK,
            generated_at=_as_text(data.get("generated_at")),
            mode=_as_text(data.get("mode")) or "real",
            data_origin=_as_text(data.get("data_origin"))
            or DATA_ORIGIN_REAL,
            thesis_title=_as_text(data.get("thesis_title")),
            candidate=_as_text(data.get("candidate")),
            fingerprint=_as_text(data.get("fingerprint")),
            human_gate_state=_as_text(data.get("human_gate_state"))
            or HUMAN_AWAITING,
        )

    def error_issues(self) -> list[Issue]:
        """阻断性问题列表。"""
        return [item for item in self.issues if item.severity == SEVERITY_ERROR]

    def warning_issues(self) -> list[Issue]:
        """提示级问题列表。"""
        return [item for item in self.issues
                if item.severity == SEVERITY_WARNING]

    def all_chapters(self) -> list[ThesisChapter]:
        """正文全部章节（论文正文章 + 补充实验章节）。"""
        return list(self.chapters) + list(self.supplementary_sections)


def integrate_thesis(parsed: Mapping[str, Any], *,
                     upstream: Mapping[str, Any] | None = None,
                     config: Mapping[str, Any] | None = None,
                     generated_at: str = "",
                     mode: str = "real",
                     data_origin: str = DATA_ORIGIN_REAL
                     ) -> IntegrationBundle:
    """执行整合计算，返回结构化结果（纯函数：不写文件、不依赖外部状态）。"""
    settings = dict(config or {})
    keyword_threshold = _as_float(
        settings.get("keyword_bridge_threshold"),
        DEFAULT_KEYWORD_BRIDGE_THRESHOLD)
    chapter_threshold = _as_float(
        settings.get("chapter_similarity_threshold"),
        DEFAULT_CHAPTER_SIMILARITY_THRESHOLD)
    paragraph_threshold = _as_float(
        settings.get("paragraph_similarity_threshold"),
        DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD)
    shingle_size = _as_int(settings.get("duplicate_shingle_size"),
                            DEFAULT_SHINGLE_SIZE)
    markers = _as_text_list(settings.get("unpublished_label_markers")) \
        or list(DEFAULT_UNPUBLISHED_LABEL_MARKERS)
    required_elements = _as_text_list(
        settings.get("acknowledgement_elements")) \
        or list(DEFAULT_ACKNOWLEDGEMENT_ELEMENTS)

    questions: list[CoreQuestion] = list(parsed["core_questions"])
    chapters: list[ThesisChapter] = list(parsed["chapters"])
    supplementary: list[ThesisChapter] = list(parsed["supplementary_sections"])

    bindings = build_reference_bindings(chapters, questions)
    reference_issues, reference_metrics = \
        check_chapter_reference_coverage(chapters, questions, bindings)

    supplementary_bindings = build_reference_bindings(supplementary, questions)
    supplementary_issues: list[Issue] = []
    for chapter in supplementary:
        if not chapter.addresses_question_ids:
            supplementary_issues.append(Issue(
                code=CODE_SUPPLEMENTARY_WITHOUT_REFERENCE,
                severity=SEVERITY_ERROR,
                subject=chapter.chapter_id,
                detail=(f"补充实验章节「{chapter.title}」没有回指任何核心问题，"
                        "补入的未发表工作必须挂在核心问题下"),
                evidence=ARTIFACT_REF_CSV))
    for binding in supplementary_bindings:
        if not binding.question_found:
            supplementary_issues.append(Issue(
                code=CODE_UNKNOWN_CORE_REFERENCE,
                severity=SEVERITY_ERROR,
                subject=binding.chapter_id,
                detail=binding.detail,
                evidence=ARTIFACT_REF_CSV))

    transitions, problem_edges = build_narrative_chain(
        chapters, questions, keyword_threshold=keyword_threshold)
    chain_issues, chain_metrics = check_narrative_chain(
        transitions, problem_edges, chapter_total=len(chapters))

    duplicates, duplicate_metrics = detect_duplicates(
        chapters, chapter_threshold=chapter_threshold,
        paragraph_threshold=paragraph_threshold,
        shingle_size=shingle_size)
    duplicate_issues = check_duplicate_content(duplicates)

    unpublished_issues, unpublished_metrics = audit_unpublished_labels(
        list(chapters) + list(supplementary), markers=markers)
    acknowledgement_issues, acknowledgement_metrics = \
        audit_acknowledgements(parsed["acknowledgements"],
                               required=required_elements)
    numbering_issues = check_chapter_numbering(chapters)

    upstream_info = dict(upstream or {})
    supplementary_issues.extend(_upstream_issues(upstream_info,
                                                 supplementary_meta=parsed[
                                                     "supplementary_meta"]))

    issues: list[Issue] = []
    issues.extend(reference_issues)
    issues.extend(supplementary_issues)
    issues.extend(chain_issues)
    issues.extend(duplicate_issues)
    issues.extend(unpublished_issues)
    issues.extend(acknowledgement_issues)
    issues.extend(numbering_issues)

    reference_rate = _as_float(reference_metrics.get("reference_rate"), 0.0)
    chain_integrity = _as_float(chain_metrics.get("chain_integrity"), 0.0)
    uniqueness = _as_float(duplicate_metrics.get("uniqueness"), 1.0)
    narrative_score = compute_narrative_score(reference_rate, chain_integrity,
                                              uniqueness)

    human_by = _as_text(parsed.get("human_confirmed_by"))
    human_at = _as_text(parsed.get("human_confirmed_at"))
    gate = HUMAN_CONFIRMED if (human_by and human_at) else HUMAN_AWAITING

    bundle = IntegrationBundle(
        questions=questions,
        chapters=chapters,
        supplementary_sections=supplementary,
        bindings=bindings + supplementary_bindings,
        transitions=transitions,
        problem_edges=problem_edges,
        duplicates=duplicates,
        issues=issues,
        acknowledgements=parsed["acknowledgements"],
        reference_metrics=reference_metrics,
        chain_metrics=chain_metrics,
        duplicate_metrics=duplicate_metrics,
        unpublished_metrics=unpublished_metrics,
        acknowledgement_metrics=acknowledgement_metrics,
        supplementary_meta=dict(parsed["supplementary_meta"]),
        upstream=upstream_info,
        narrative_score=narrative_score,
        overall_state=STATE_INTEGRATED,
        generated_at=generated_at or utc_now_iso(),
        mode=mode,
        data_origin=data_origin,
        thesis_title=_as_text(parsed.get("thesis_title")),
        candidate=_as_text(parsed.get("candidate")),
        human_gate_state=gate,
        human_confirmed_by=human_by,
        human_confirmed_at=human_at,
    )
    bundle.overall_state = (STATE_INTEGRATED if not bundle.error_issues()
                            else STATE_NEEDS_REWORK)
    bundle.fingerprint = sha256_obj({
        "core_questions": [item.to_dict() for item in questions],
        "chapters": [item.to_dict() for item in chapters],
        "supplementary_sections": [item.to_dict() for item in supplementary],
        "reference_bindings": [item.to_dict() for item in bundle.bindings],
        "chain_transitions": [item.to_dict() for item in transitions],
        "problem_edges": [item.to_dict() for item in problem_edges],
        "duplicate_findings": [item.to_dict() for item in duplicates],
        "issues": [item.to_dict() for item in issues],
        "narrative_score": narrative_score,
    })
    return bundle


def _upstream_issues(upstream: Mapping[str, Any],
                      *, supplementary_meta: Mapping[str, Any]
                      ) -> list[Issue]:
    """把上游 094 的可用性如实转成问题项（不可用记为提示，不伪造内容）。"""
    issues: list[Issue] = []
    if not _as_bool(upstream.get("available"), default=False):
        issues.append(Issue(
            code=CODE_UPSTREAM_UNAVAILABLE,
            severity=SEVERITY_WARNING,
            subject=f"upstream_{UPSTREAM_STEP:03d}",
            detail=("上游 094 补充实验产物不可用："
                    f"{_as_text(upstream.get('reason')) or '未登记原因'}"
                    "；本次未据此推断任何补充实验内容"),
            evidence=ARTIFACT_JSON))
        return issues
    declared = _as_int(supplementary_meta.get("declared_closure_total"), 0)
    observed = _as_int(upstream.get("closure_total"), 0)
    if declared and observed and declared != observed:
        issues.append(Issue(
            code=CODE_UPSTREAM_COUNT_MISMATCH,
            severity=SEVERITY_WARNING,
            subject=f"upstream_{UPSTREAM_STEP:03d}",
            detail=(f"补充实验登记的闭环条数 {declared} 与上游 094 实际"
                    f"闭环条数 {observed} 不一致，请核对补入内容"),
            evidence=ARTIFACT_JSON))
    return issues


# ---------------------------------------------------------------------------
# 13. 产物渲染：Markdown 全文
# ---------------------------------------------------------------------------


def render_draft_markdown(bundle: IntegrationBundle) -> str:
    """渲染学位论文整合稿的中文全文（与 PDF 同源，便于人工逐节复核）。"""
    lines: list[str] = []
    lines.append("# 097 学位论文整合稿（Thesis Integration Draft）")
    lines.append("")
    lines.append(f"> 题名：{bundle.thesis_title or '未登记'}")
    lines.append(f"> 作者：{bundle.candidate or '未登记'}")
    lines.append(f"> 生成时间（UTC）：{bundle.generated_at}")
    lines.append(f"> 数据来源：{bundle.data_origin}；运行模式：{bundle.mode}")
    lines.append(f"> 总体状态：{bundle.overall_state}")
    lines.append(f"> 叙事统一度：{bundle.narrative_score}")
    lines.append(f"> 指纹（SHA-256）：{bundle.fingerprint}")
    lines.append("")
    lines.append("## 0. 核对声明与边界")
    lines.append("")
    lines.append(f"- 叙事线索标记：`{NARRATIVE_TAG}`")
    lines.append(f"- 去重标记：`{DUPLICATE_TAG}`")
    lines.append(f"- 未发表标注标记：`{UNPUBLISHED_TAG}`")
    lines.append(f"- 致谢标记：`{ACKNOWLEDGEMENT_TAG}`")
    lines.append(f"- 补充实验标记：`{SUPPLEMENT_TAG}`")
    lines.append(f"- {SCOPE_STATEMENT}")
    lines.append(f"- {UPSTREAM_STATEMENT}")
    if bundle.data_origin == DATA_ORIGIN_SELFTEST:
        lines.append(f"- {SYNTHETIC_STATEMENT}")
    lines.append("")
    lines.append("## 1. 核心问题清单")
    lines.append("")
    lines.append(io.markdown_table(
        ["问题编号", "陈述", "关键词", "承接的上游问题", "被哪些章节回指"],
        [[question.question_id, question.statement,
          "、".join(question.keywords) or "-",
          "、".join(question.depends_on) or "-",
          "、".join(sorted({
              binding.chapter_id for binding in bundle.bindings
              if binding.question_id == question.question_id
              and binding.question_found})) or "无"]
         for question in bundle.questions],
    ))
    lines.append("")
    lines.append("## 2. 章节回指表")
    lines.append("")
    lines.append(io.markdown_table(
        ["章号", "章节编号", "章节标题", "回指核心问题", "问题已登记",
         "正文出现回指标记", "发表状态", "说明"],
        [[binding.chapter_number or "-", binding.chapter_id,
          binding.chapter_title,
          binding.question_id or "-",
          "是" if binding.question_found else "否",
          "是" if binding.chapter_has_marker else "否",
          PUBLICATION_STATUS_LABELS.get(
              _chapter_status(bundle, binding.chapter_id),
              _chapter_status(bundle, binding.chapter_id)),
          binding.detail]
         for binding in bundle.bindings],
    ))
    lines.append("")
    lines.append("## 3. 叙事线索（问题承接关系）")
    lines.append("")
    lines.append(io.markdown_table(
        ["序号", "前章", "后章", "承接关系", "共享问题", "承接的问题",
         "关键词相似度", "是否连通", "说明"],
        [[item.index, item.from_chapter, item.to_chapter,
          RELATION_LABELS.get(item.relation, item.relation),
          "、".join(item.shared_question_ids) or "-",
          "、".join(item.inherited_question_ids) or "-",
          f"{item.keyword_similarity:.4f}",
          "是" if item.linked else "否", item.detail]
         for item in bundle.transitions],
    ))
    lines.append("")
    lines.append("跨章问题继承边：")
    lines.append("")
    lines.append(io.markdown_table(
        ["前章", "后章", "后章回指的问题", "所依赖的上游问题", "依据"],
        [[edge.from_chapter, edge.to_chapter, edge.question_id,
          edge.depends_on_id, edge.reason] for edge in bundle.problem_edges],
    ))
    lines.append("")
    lines.append("## 4. 重复内容核对（论文拼盘检查）")
    lines.append("")
    lines.append(f"- 章对总数：{bundle.duplicate_metrics.get('chapter_pair_total')}")
    lines.append(f"- 命中近重复的章对："
                 f"{bundle.duplicate_metrics.get('chapter_pair_flagged')}")
    lines.append(f"- 重复段落命中：{bundle.duplicate_metrics.get('paragraph_hit_total')}")
    lines.append(f"- 唯一性：{bundle.duplicate_metrics.get('uniqueness')}")
    lines.append("")
    if bundle.duplicates:
        lines.append(io.markdown_table(
            ["命中编号", "类型", "左章", "右章", "相似度", "左定位", "右定位",
             "说明"],
            [[item.finding_id, item.kind, item.left_chapter,
              item.right_chapter, f"{item.similarity:.4f}",
              item.left_locator, item.right_locator, item.detail]
             for item in bundle.duplicates],
        ))
    else:
        lines.append("未检出跨章重复段落或近重复章节。")
        lines.append("")
    lines.append("## 5. 未发表工作标注核对")
    lines.append("")
    lines.append(io.markdown_table(
        ["章节编号", "章节标题", "发表状态", "命中的标注词", "有未发表说明"],
        [[row["chapter_id"], row["title"],
          PUBLICATION_STATUS_LABELS.get(row["publication_status"],
                                       row["publication_status"]),
          "、".join(row["label_markers"]) or "无",
          "是" if row["has_unpublished_note"] else "否"]
         for row in bundle.unpublished_metrics.get("label_rows", [])],
    ))
    lines.append("")
    lines.append(f"- 未发表类章节总数："
                 f"{bundle.unpublished_metrics.get('unpublished_chapter_total')}")
    lines.append(f"- 已如实标注："
                 f"{bundle.unpublished_metrics.get('labelled_chapter_total')}")
    lines.append(f"- 未如实标注："
                 f"{bundle.unpublished_metrics.get('unlabelled_chapter_total')}")
    lines.append("")
    lines.append("## 6. 致谢")
    lines.append("")
    lines.append(io.markdown_table(
        ["要素", "条目数", "内容"],
        [[ACKNOWLEDGEMENT_ELEMENT_LABELS.get(row["element"], row["element"]),
          row["entry_total"], "；".join(row["entries"]) or "（空）"]
         for row in bundle.acknowledgement_metrics.get("element_rows", [])],
    ))
    lines.append("")
    if bundle.acknowledgements.statement:
        lines.append(bundle.acknowledgements.statement)
        lines.append("")
    lines.append("## 7. 补充实验章节（来自 094）")
    lines.append("")
    upstream = bundle.upstream
    lines.append(f"- 上游 094 可用：{upstream.get('available')}")
    lines.append(f"- 上游路径：{upstream.get('path') or '不可用'}")
    lines.append(f"- 上游说明：{upstream.get('detail') or '-'}")
    lines.append(f"- 不可用原因：{upstream.get('reason') or '-'}")
    lines.append(f"- 补入的补充章节数：{len(bundle.supplementary_sections)}")
    lines.append("")
    for chapter in bundle.supplementary_sections:
        lines.append(f"### {chapter.number} {chapter.title}")
        lines.append("")
        lines.append(f"- 回指核心问题："
                     f"{'、'.join(chapter.addresses_question_ids) or '无'}")
        lines.append(f"- 发表状态："
                     f"{PUBLICATION_STATUS_LABELS.get(chapter.publication_status, chapter.publication_status)}")
        if chapter.publication_status in UNPUBLISHED_STATUSES:
            lines.append(f"- {UNPUBLISHED_LABEL_PREFIX} {chapter.unpublished_note}")
        lines.append("")
        lines.append(chapter.body)
        lines.append("")
    lines.append("## 8. 学位论文正文（整合后）")
    lines.append("")
    for chapter in bundle.chapters:
        lines.append(f"### {chapter.number} {chapter.title}")
        lines.append("")
        lines.append(f"- 回指核心问题："
                     f"{'、'.join(chapter.addresses_question_ids) or '无'}")
        lines.append(f"- 发表状态："
                     f"{PUBLICATION_STATUS_LABELS.get(chapter.publication_status, chapter.publication_status)}")
        if chapter.publication_status in UNPUBLISHED_STATUSES:
            lines.append(f"- {UNPUBLISHED_LABEL_PREFIX} {chapter.unpublished_note}")
        lines.append("")
        lines.append(chapter.body)
        lines.append("")
    lines.append("## 9. 问题清单")
    lines.append("")
    if bundle.issues:
        lines.append(io.markdown_table(
            ["级别", "代码", "对象", "说明", "证据"],
            [[item.severity, item.code, item.subject, item.detail,
              item.evidence] for item in bundle.issues],
        ))
    else:
        lines.append("本次整合未发现阻断性问题或提示项。")
        lines.append("")
    lines.append("## 10. 边界声明")
    lines.append("")
    lines.append("1. 本程序只做学位论文的结构层整合核对，不评价学术贡献。")
    lines.append("2. 未发表工作按录入的发表状态如实标注，不代作者判断可否公开。")
    lines.append("3. 致谢要素按登记表齐备性检查，不代作者与导师签署致谢。")
    lines.append("4. 上游 094 补充实验缺失时如实记为不可用，不推断其内容。")
    lines.append("5. 自检模式使用合成材料，其产物不是研究证据。")
    lines.append("")
    return "\n".join(lines)


def _chapter_status(bundle: IntegrationBundle, chapter_id: str) -> str:
    """查章节的发表状态。"""
    for chapter in bundle.all_chapters():
        if chapter.chapter_id == chapter_id:
            return chapter.publication_status
    return "unknown"


# ---------------------------------------------------------------------------
# 14. 产物渲染：PDF 逻辑行 / JSON / CSV
# ---------------------------------------------------------------------------


def draft_pdf_lines(bundle: IntegrationBundle) -> list[str]:
    """渲染整合稿的 PDF 逻辑行（随后由 wrap_for_pdf 转写并折行）。"""
    lines: list[str] = []
    lines.append("# THESIS INTEGRATION DRAFT / 学位论文整合稿")
    lines.append(f"Title: {bundle.thesis_title or 'not recorded'}")
    lines.append(f"Candidate: {bundle.candidate or 'not recorded'}")
    lines.append(f"Generated at: {bundle.generated_at}")
    lines.append(f"Mode: {bundle.mode} | Data origin: {bundle.data_origin}")
    lines.append(f"Overall state: {bundle.overall_state}")
    lines.append(f"Narrative score: {bundle.narrative_score}")
    lines.append(f"Fingerprint: {bundle.fingerprint}")
    lines.append("")
    lines.append("## DECLARATIONS / 核对声明")
    lines.append(NARRATIVE_TAG)
    lines.append(DUPLICATE_TAG)
    lines.append(UNPUBLISHED_TAG)
    lines.append(ACKNOWLEDGEMENT_TAG)
    lines.append(SUPPLEMENT_TAG)
    lines.append(SCOPE_STATEMENT)
    lines.append(UPSTREAM_STATEMENT)
    if bundle.data_origin == DATA_ORIGIN_SELFTEST:
        lines.append(SYNTHETIC_STATEMENT)
    lines.append("")
    lines.append("## CORE QUESTIONS / 核心问题")
    for question in bundle.questions:
        lines.append(f"  [{question.question_id}] {question.statement}")
        lines.append(f"      keywords: {', '.join(question.keywords) or '-'}"
                     f" | depends_on: "
                     f"{', '.join(question.depends_on) or '-'}")
    lines.append("")
    lines.append("## REFERENCE TABLE / 章节回指表")
    for binding in bundle.bindings:
        lines.append(f"  {binding.chapter_number or '-'} "
                     f"{binding.chapter_id} -> {binding.question_id} "
                     f"| found={binding.question_found} "
                     f"| marker={binding.chapter_has_marker}")
        lines.append(f"      {binding.detail}")
    lines.append("")
    lines.append("## NARRATIVE CHAIN / 叙事线索")
    for item in bundle.transitions:
        lines.append(f"  [{item.index}] {item.from_chapter} -> "
                     f"{item.to_chapter} | {item.relation} "
                     f"| shared={','.join(item.shared_question_ids) or '-'}"
                     f" | inherited="
                     f"{','.join(item.inherited_question_ids) or '-'} "
                     f"| kw={item.keyword_similarity:.4f} "
                     f"| linked={item.linked}")
    lines.append("  Problem edges (cross-chapter inheritance):")
    for edge in bundle.problem_edges:
        lines.append(f"    {edge.from_chapter} -> {edge.to_chapter} "
                     f"| {edge.question_id} depends_on {edge.depends_on_id}")
    lines.append(f"  Chain integrity: "
                 f"{bundle.chain_metrics.get('chain_integrity')} | "
                 f"breaks: {bundle.chain_metrics.get('break_total')} | "
                 f"relation counts: "
                 f"{bundle.chain_metrics.get('relation_counts')}")
    lines.append("")
    lines.append("## DUPLICATE CHECK / 重复内容核对")
    lines.append(f"  Chapter pairs: {bundle.duplicate_metrics.get('chapter_pair_total')}"
                 f" | flagged: "
                 f"{bundle.duplicate_metrics.get('chapter_pair_flagged')} "
                 f"| paragraph hits: "
                 f"{bundle.duplicate_metrics.get('paragraph_hit_total')} "
                 f"| uniqueness: {bundle.duplicate_metrics.get('uniqueness')}")
    for item in bundle.duplicates:
        lines.append(f"  {item.finding_id} {item.kind} "
                     f"{item.left_chapter} vs {item.right_chapter} "
                     f"| sim={item.similarity:.4f} | {item.detail}")
    lines.append("")
    lines.append("## UNPUBLISHED LABELS / 未发表标注")
    for row in bundle.unpublished_metrics.get("label_rows", []):
        lines.append(f"  {row['chapter_id']} | {row['title']} | "
                     f"{row['publication_status']} | markers="
                     f"{','.join(row['label_markers']) or '-'} | "
                     f"note={row['has_unpublished_note']}")
    lines.append(f"  Unpublished total: "
                 f"{bundle.unpublished_metrics.get('unpublished_chapter_total')} "
                 f"| labelled: "
                 f"{bundle.unpublished_metrics.get('labelled_chapter_total')} "
                 f"| unlabelled: "
                 f"{bundle.unpublished_metrics.get('unlabelled_chapter_total')}")
    lines.append("")
    lines.append("## ACKNOWLEDGEMENT / 致谢")
    for row in bundle.acknowledgement_metrics.get("element_rows", []):
        lines.append(f"  {row['element']} | {row['label']} | "
                     f"entries={row['entry_total']} | "
                     f"{'; '.join(row['entries']) or '(empty)'}")
    if bundle.acknowledgements.statement:
        lines.append(f"  statement: {bundle.acknowledgements.statement}")
    lines.append("")
    lines.append("## SUPPLEMENT / 补充实验章节")
    upstream = bundle.upstream
    lines.append(f"  Upstream {UPSTREAM_STEP} available: "
                 f"{upstream.get('available')}")
    lines.append(f"  Path: {upstream.get('path') or 'not available'}")
    lines.append(f"  Detail: {upstream.get('detail') or '-'}")
    lines.append(f"  Reason: {upstream.get('reason') or '-'}")
    lines.append(f"  Integrated supplementary sections: "
                 f"{len(bundle.supplementary_sections)}")
    for chapter in bundle.supplementary_sections:
        lines.append(f"    {chapter.number} {chapter.title} | "
                     f"questions="
                     f"{','.join(chapter.addresses_question_ids) or '-'} | "
                     f"status={chapter.publication_status}")
        if chapter.publication_status in UNPUBLISHED_STATUSES:
            lines.append(f"      {UNPUBLISHED_LABEL_PREFIX} "
                         f"{chapter.unpublished_note}")
        for body_line in chapter.body.splitlines():
            if body_line.strip():
                lines.append(f"      {body_line.strip()}")
    lines.append("")
    lines.append("## THESIS BODY / 学位论文正文")
    for chapter in bundle.chapters:
        lines.append(f"### {chapter.number} {chapter.title}")
        lines.append(f"  questions: "
                     f"{','.join(chapter.addresses_question_ids) or '-'} | "
                     f"status={chapter.publication_status}")
        if chapter.publication_status in UNPUBLISHED_STATUSES:
            lines.append(f"  {UNPUBLISHED_LABEL_PREFIX} "
                         f"{chapter.unpublished_note}")
        for body_line in chapter.body.splitlines():
            if body_line.strip():
                lines.append(f"  {body_line.strip()}")
        lines.append("")
    lines.append("## ISSUES / 问题清单")
    if bundle.issues:
        for item in bundle.issues:
            lines.append(f"  [{item.severity}] {item.code} {item.subject} "
                         f"| {item.detail}")
    else:
        lines.append("  no blocking issue and no warning recorded")
    lines.append("")
    lines.append("## SCOPE / 边界声明")
    lines.append("1. Structural integration check only; no academic judgement.")
    lines.append("2. Unpublished work is labelled exactly as recorded.")
    lines.append("3. Acknowledgement completeness is checked, not signed.")
    lines.append("4. Upstream 094 availability is recorded as observed.")
    lines.append("5. Synthetic self-test material is not research evidence.")
    return lines


def render_integration_json(bundle: IntegrationBundle,
                            pdf_validation: Mapping[str, Any]
                            ) -> dict[str, Any]:
    """结构化整合报告（JSON 载荷）。"""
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
    payload["narrative_tag"] = NARRATIVE_TAG
    payload["duplicate_tag"] = DUPLICATE_TAG
    payload["unpublished_tag"] = UNPUBLISHED_TAG
    payload["acknowledgement_tag"] = ACKNOWLEDGEMENT_TAG
    payload["supplement_tag"] = SUPPLEMENT_TAG
    payload["scope_statement"] = SCOPE_STATEMENT
    payload["upstream_statement"] = UPSTREAM_STATEMENT
    payload["disclaimers"] = [
        SCOPE_STATEMENT,
        UPSTREAM_STATEMENT,
        "未发表工作按录入的发表状态如实标注，程序不代作者判断可否公开。",
        "致谢要素只做齐备性检查，程序不代作者与导师签署致谢。",
        "重复内容命中须由作者人工去重，程序不替作者改写正文。",
        "自检模式使用合成材料，其产物不是研究证据。",
    ]
    return payload


def render_chain_json(bundle: IntegrationBundle) -> dict[str, Any]:
    """叙事链图（节点 + 相邻边 + 问题继承边 + 指标）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "generated_at": bundle.generated_at,
        "nodes": [
            {
                "id": chapter.chapter_id,
                "number": chapter.number,
                "title": chapter.title,
                "addresses_question_ids": list(chapter.addresses_question_ids),
                "publication_status": chapter.publication_status,
                "origin": chapter.origin,
                "order": chapter.order,
            }
            for chapter in bundle.all_chapters()
        ],
        "adjacency": [item.to_dict() for item in bundle.transitions],
        "problem_edges": [item.to_dict() for item in bundle.problem_edges],
        "metrics": dict(bundle.chain_metrics),
        "narrative_score": bundle.narrative_score,
        "overall_state": bundle.overall_state,
        "statement": NARRATIVE_TAG,
    }


def reference_table_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """章节回指表（CSV 明细）。"""
    rows: list[dict[str, Any]] = []
    for binding in bundle.bindings:
        rows.append({
            "chapter_number": binding.chapter_number,
            "chapter_id": binding.chapter_id,
            "chapter_title": binding.chapter_title,
            "question_id": binding.question_id,
            "question_statement": binding.question_statement,
            "question_found": "1" if binding.question_found else "0",
            "marker_in_body": "1" if binding.chapter_has_marker else "0",
            "publication_status": _chapter_status(bundle, binding.chapter_id),
            "detail": binding.detail,
        })
    return rows


def duplicate_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """重复内容明细（CSV）。"""
    return [{
        "finding_id": item.finding_id,
        "kind": item.kind,
        "left_chapter": item.left_chapter,
        "right_chapter": item.right_chapter,
        "similarity": f"{item.similarity:.4f}",
        "left_locator": item.left_locator,
        "right_locator": item.right_locator,
        "detail": item.detail,
    } for item in bundle.duplicates]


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


def render_verification_payload(bundle: IntegrationBundle,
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
        "narrative_score": bundle.narrative_score,
        "requires_human": True,
        "human_gate_state": bundle.human_gate_state,
        "error_issue_total": len(bundle.error_issues()),
        "warning_issue_total": len(bundle.warning_issues()),
        "offline": True,
        "note": ("本步只做学位论文的结构层整合核对：回指核心问题、叙事承接"
                 "链、跨章重复、未发表标注与致谢要素齐备性全部由输入与上游"
                 "产物复算得到；程序不评价学术贡献、不代写结论、不代签致谢。"),
    }


# ---------------------------------------------------------------------------
# 15. 输入装载与上游读取
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    """读取整合材料；缺文件由框架抛 EvidenceError 阻塞。"""
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise MissingInputError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，"
            f"收到 {type(payload).__name__}")
    return {str(key): value for key, value in payload.items()}


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读 094 补充实验产物（可选）；缺失不算失败，如实记 available=false。"""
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
            "closure_total": 0,
            "reason": (f"上游 {UPSTREAM_STEP:03d} 产物不存在（按可选输入处理，"
                       "不推断其内容）"),
        }
    names: list[str] = []
    digest = ""
    detail = ""
    closure_total = 0
    try:
        base = view.path
        if base.is_file():
            files = [base]
            names = [base.name]
            digest = io.sha256_file(base)
            detail = f"单文件上游，{base.stat().st_size} 字节"
        else:
            files = sorted(path for path in base.rglob("*")
                           if path.is_file() and not path.name.startswith("."))
            names = [path.relative_to(base).as_posix() for path in files]
            digest = io.sha256_bytes("".join(
                io.sha256_file(path) for path in files).encode("ascii"))
            detail = f"目录型上游，含 {len(files)} 个文件"
        closure_total = _count_upstream_closures(files)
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
        "closure_total": closure_total,
        "reason": "",
    }


def _count_upstream_closures(files: Sequence[Any]) -> int:
    """从上游 094 的实验汇总 JSON 里读出承诺闭环条数（读不到就记 0）。"""
    for path in files:
        if _Path(path).name != "experiment_summary.json":
            continue
        try:
            data = io.read_json(_Path(path))
        except (OSError, ValueError):
            continue
        closure = data.get("closure") if isinstance(data, Mapping) else None
        if isinstance(closure, list):
            return len(closure)
    return 0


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

    内容全部是刻意区分词面的合成段落，以便重复内容检测有确定的期望值；
    任何一处都不得被当作研究证据或结论。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "evidence_origin": DATA_ORIGIN_SELFTEST,
        "thesis": {
            "title": "Synthetic Thesis On Integration",
            "candidate": "Synthetic Candidate A",
        },
        "core_questions": [
            {"question_id": "Q1",
             "statement": "Synthetic primary question about the registry",
             "keywords": ["alpha", "registry"], "depends_on": []},
            {"question_id": "Q2",
             "statement": "Synthetic secondary question about the sweep",
             "keywords": ["gamma", "sweep"], "depends_on": ["Q1"]},
            {"question_id": "Q3",
             "statement": "Synthetic tertiary question about handover",
             "keywords": ["delta", "handover"], "depends_on": ["Q2"]},
        ],
        "chapters": [
            {"chapter_id": "C1", "number": "1",
             "title": "Synthetic Chapter One",
             "body": ("This synthetic chapter addresses core question Q1. "
                      "It records the sampling plan, the registry "
                      "conventions, and the frozen protocol reference used "
                      "by every synthetic cohort.\n\n"
                      "The registration discipline is fixed before data "
                      "collection begins, so later chapters can cite the "
                      "same identifiers without renegotiation."),
             "keywords": ["alpha"],
             "addresses_question_ids": ["Q1"],
             "publication_status": "published"},
            {"chapter_id": "C2", "number": "2",
             "title": "Synthetic Chapter Two",
             "body": ("This synthetic chapter addresses core question Q2 "
                      "and carries the UNPUBLISHED marker for the sweep "
                      "material that is not released yet.\n\n"
                      "The robustness sweep runs across three noise levels "
                      "and keeps a deviation ledger for each synthetic "
                      "run, where failed and incomplete runs are filed "
                      "beside the successful ones."),
             "keywords": ["gamma"],
             "addresses_question_ids": ["Q2"],
             "publication_status": "unpublished",
             "unpublished_note": "Synthetic note: sweep material withheld."},
            {"chapter_id": "C3", "number": "3",
             "title": "Synthetic Chapter Three",
             "body": ("This synthetic chapter addresses core question Q3 "
                      "and closes the handover plan toward the follow-up "
                      "study.\n\n"
                      "Boundary conditions are written out explicitly so "
                      "that no later reader mistakes a narrow outcome for "
                      "a general one, and the open questions stay listed "
                      "until the follow-up work is actually finished."),
             "keywords": ["delta"],
             "addresses_question_ids": ["Q3"],
             "publication_status": "published"},
        ],
        "supplementary": {
            "source_step": UPSTREAM_STEP,
            "declared_closure_total": 1,
            "notes": ["Synthetic note: one supplementary commitment closed."],
            "sections": [
                {"chapter_id": "S1", "number": "S1",
                 "title": "Synthetic Supplement Section",
                 "body": ("This synthetic supplement addresses core question "
                          "Q3 and is flagged UNPUBLISHED while the extra "
                          "measurement batch is still under embargo.\n\n"
                          "The extra batch reuses the frozen instrumentation "
                          "layout, so the archived measurements remain "
                          "comparable with the earlier sweep outputs."),
                 "keywords": ["epsilon"],
                 "addresses_question_ids": ["Q3"],
                 "publication_status": "unpublished",
                 "unpublished_note": "Synthetic note: extra batch embargoed."},
            ],
        },
        "acknowledgements": {
            "elements": {
                "supervisors": ["Synthetic Supervisor S"],
                "advisors": ["Synthetic Advisor A"],
                "funding": ["Synthetic Grant G"],
                "data_providers": ["Synthetic Data Depot D"],
                "family": ["Synthetic Family F"],
                "colleagues": ["Synthetic Colleague C"],
            },
            "statement": "Synthetic acknowledgement statement.",
        },
        "human_confirmation": {
            "confirmed_by": "Synthetic Candidate A",
            "confirmed_at": "2026-11-16T09:00:00+00:00",
            "note": "Synthetic confirmation of the integrated draft.",
        },
    }


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例；不依赖外部文件、网络或全局可变状态。

    覆盖：文本与相似度内核（已知参考值）、数据模型往返、输入解析的异常
    分支、核心问题回指存在性、叙事链（含断链分支）、跨章重复内容检测、
    未发表标注缺失分支、致谢要素缺失分支、问题编号跳号分支、PDF 字节结构
    与 xref 偏移自校验（含负例）。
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
    cases.append(_case("token_set_cjk_single_chars",
                       sorted(token_set("甲乙")), ["乙", "甲"]))
    cases.append(_case("term_frequencies_counts",
                       term_frequencies("a a b")["a"], 2))
    cases.append(_case("split_paragraphs_two",
                       len(split_paragraphs("first block\n\nsecond block")), 2))
    cases.append(_case("split_paragraphs_single",
                       len(split_paragraphs("only one line")), 1))
    cases.append(_case("percentile_median_known",
                       _round(_percentile([1.0, 2.0, 3.0, 4.0], 0.5)), 2.5))
    cases.append(_case("percentile_empty", _percentile([], 0.5), 0.0))
    cases.append(_case("mean_known", _round(_mean([1.0, 2.0, 3.0])), 2.0))
    cases.append(_case("sample_std_known",
                       _round(_sample_std([2, 4, 4, 4, 5, 5, 7, 9])), 2.1381))
    cases.append(_case("sample_std_single", _sample_std([5.0]), 0.0))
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

    # ---- B. 数据模型往返 ----
    material = _selftest_material()
    parsed = parse_input(material)
    question = parsed["core_questions"][0]
    chapter = parsed["chapters"][0]
    cases.append(_case("question_roundtrip",
                       CoreQuestion.from_dict(question.to_dict()).to_dict(),
                       question.to_dict()))
    cases.append(_case("chapter_roundtrip",
                       ThesisChapter.from_dict(chapter.to_dict()).to_dict(),
                       chapter.to_dict()))
    cases.append(_case("acknowledgement_roundtrip",
                       AcknowledgementBlock.from_dict(
                           parsed["acknowledgements"].to_dict()).to_dict(),
                       parsed["acknowledgements"].to_dict()))
    binding_probe = ReferenceBinding(chapter_id="C1", question_id="Q1",
                                      question_found=True)
    cases.append(_case("binding_roundtrip",
                       ReferenceBinding.from_dict(
                           binding_probe.to_dict()).to_dict(),
                       binding_probe.to_dict()))
    transition_probe = ChainTransition(index=1, from_chapter="C1",
                                       to_chapter="C2",
                                       relation=RELATION_SHARED_QUESTION,
                                       linked=True)
    cases.append(_case("transition_roundtrip",
                       ChainTransition.from_dict(
                           transition_probe.to_dict()).to_dict(),
                       transition_probe.to_dict()))
    edge_probe = ProblemEdge(from_chapter="C1", to_chapter="C2",
                              question_id="Q2", depends_on_id="Q1")
    cases.append(_case("problem_edge_roundtrip",
                       ProblemEdge.from_dict(edge_probe.to_dict()).to_dict(),
                       edge_probe.to_dict()))
    duplicate_probe = DuplicateFinding(finding_id="DUP-P-001",
                                       kind=DUPLICATE_PARAGRAPH,
                                       left_chapter="C1",
                                       right_chapter="C2", similarity=0.75)
    cases.append(_case("duplicate_roundtrip",
                       DuplicateFinding.from_dict(
                           duplicate_probe.to_dict()).to_dict(),
                       duplicate_probe.to_dict()))
    issue_probe = Issue(code=CODE_NARRATIVE_CHAIN_BREAK,
                         severity=SEVERITY_ERROR, subject="C1->C2")
    cases.append(_case("issue_roundtrip",
                       Issue.from_dict(issue_probe.to_dict()).to_dict(),
                       issue_probe.to_dict()))

    # ---- C. 输入解析 ----
    cases.append(_case("parse_question_count",
                       len(parsed["core_questions"]), 3))
    cases.append(_case("parse_chapter_count", len(parsed["chapters"]), 3))
    cases.append(_case("parse_supplementary_count",
                       len(parsed["supplementary_sections"]), 1))
    cases.append(_case("parse_synthetic_flag", parsed["synthetic"], True))
    cases.append(_case("parse_notice_kept", parsed["notice"], SELFTEST_NOTICE))
    cases.append(_case("parse_thesis_title", parsed["thesis_title"],
                       "Synthetic Thesis On Integration"))
    duplicate_question = _deep_copy(material)
    duplicate_question["core_questions"][1]["question_id"] = "Q1"
    cases.append(_expect_raises("duplicate_question_id_raises",
                                CoreQuestionError,
                                lambda: parse_input(duplicate_question)))
    missing_statement = _deep_copy(material)
    missing_statement["core_questions"][0].pop("statement")
    cases.append(_expect_raises("missing_question_statement_raises",
                                CoreQuestionError,
                                lambda: parse_input(missing_statement)))
    dangling_dependency = _deep_copy(material)
    dangling_dependency["core_questions"][0]["depends_on"] = ["Q9"]
    cases.append(_expect_raises("dangling_dependency_raises",
                                CoreQuestionError,
                                lambda: parse_input(dangling_dependency)))
    duplicate_chapter = _deep_copy(material)
    duplicate_chapter["chapters"][1]["chapter_id"] = "C1"
    cases.append(_expect_raises("duplicate_chapter_id_raises",
                                ChapterStructureError,
                                lambda: parse_input(duplicate_chapter)))
    missing_title = _deep_copy(material)
    missing_title["chapters"][0].pop("title")
    cases.append(_expect_raises("missing_chapter_title_raises",
                                ChapterStructureError,
                                lambda: parse_input(missing_title)))
    empty_body = _deep_copy(material)
    empty_body["chapters"][0]["body"] = "   "
    cases.append(_expect_raises("empty_chapter_body_raises",
                                ChapterStructureError,
                                lambda: parse_input(empty_body)))
    cases.append(_expect_raises("empty_questions_raises", CoreQuestionError,
                                lambda: parse_input({"chapters": []})))
    bad_ack = _deep_copy(material)
    bad_ack["acknowledgements"]["elements"]["funding"] = 123
    cases.append(_expect_raises("bad_acknowledgement_type_raises",
                                AcknowledgementError,
                                lambda: parse_input(bad_ack)))
    cases.append(_expect_raises("non_object_input_raises", ThesisSchemaError,
                                lambda: parse_input([1, 2, 3])))

    # ---- D. 正常分支整合 ----
    bundle = integrate_thesis(parsed, upstream={
        "step": UPSTREAM_STEP, "available": False,
        "path": "", "reason": "selftest: upstream intentionally absent",
        "closure_total": 0,
    }, generated_at="2026-11-16T10:00:00+00:00", mode="selftest",
        data_origin=DATA_ORIGIN_SELFTEST)
    cases.append(_case("bundle_chapter_total", len(bundle.chapters), 3))
    cases.append(_case("bundle_binding_total", len(bundle.bindings), 4))
    cases.append(_case("bundle_transition_total", len(bundle.transitions), 2))
    cases.append(_case("bundle_problem_edge_total",
                       len(bundle.problem_edges), 2))
    cases.append(_case("bundle_duplicate_total", len(bundle.duplicates), 0))
    cases.append(_case("bundle_reference_rate",
                       bundle.reference_metrics["reference_rate"], 1.0))
    cases.append(_case("bundle_chain_integrity",
                       bundle.chain_metrics["chain_integrity"], 1.0))
    cases.append(_case("bundle_break_total",
                       bundle.chain_metrics["break_total"], 0))
    cases.append(_case("bundle_narrative_score",
                       bundle.narrative_score, 1.0))
    cases.append(_case("bundle_overall_integrated",
                       bundle.overall_state, STATE_INTEGRATED))
    cases.append(_case("bundle_no_error_issue",
                       len(bundle.error_issues()), 0))
    cases.append(_case("bundle_warning_issue_present",
                       len(bundle.warning_issues()) >= 1, True))
    cases.append(_case("bundle_unpublished_total",
                       bundle.unpublished_metrics["unpublished_chapter_total"],
                       2))
    cases.append(_case("bundle_unpublished_labelled",
                       bundle.unpublished_metrics["labelled_chapter_total"],
                       2))
    cases.append(_case("bundle_ack_completeness",
                       bundle.acknowledgement_metrics["completeness"], 1.0))
    cases.append(_case("bundle_human_gate_confirmed",
                       bundle.human_gate_state, HUMAN_CONFIRMED))
    cases.append(_case("bundle_fingerprint_length", len(bundle.fingerprint),
                       64))
    cases.append(_case("bundle_relation_counts_shared",
                       bundle.chain_metrics["relation_counts"][
                           RELATION_INHERITS_QUESTION], 2))
    cases.append(_case("bundle_roundtrip",
                       IntegrationBundle.from_dict(
                           bundle.to_dict()).to_dict(), bundle.to_dict()))

    # ---- E. 分支：章无回指 ----
    no_reference = _deep_copy(material)
    no_reference["chapters"][1]["addresses_question_ids"] = []
    no_reference_bundle = integrate_thesis(parse_input(no_reference))
    codes = [item.code for item in no_reference_bundle.error_issues()]
    cases.append(_case("branch_missing_reference_detected",
                       CODE_CHAPTER_WITHOUT_REFERENCE in codes, True))
    cases.append(_case("branch_missing_reference_rate",
                       no_reference_bundle.reference_metrics["reference_rate"],
                       0.6667))
    cases.append(_case("branch_missing_reference_state",
                       no_reference_bundle.overall_state,
                       STATE_NEEDS_REWORK))
    unknown_reference = _deep_copy(material)
    unknown_reference["chapters"][1]["addresses_question_ids"] = ["Q7"]
    unknown_bundle = integrate_thesis(parse_input(unknown_reference))
    unknown_codes = [item.code for item in unknown_bundle.error_issues()]
    cases.append(_case("branch_unknown_reference_detected",
                       CODE_UNKNOWN_CORE_REFERENCE in unknown_codes, True))
    uncovered = _deep_copy(material)
    uncovered["chapters"][2]["addresses_question_ids"] = []
    uncovered_bundle = integrate_thesis(parse_input(uncovered))
    uncovered_codes = [item.code for item in uncovered_bundle.issues]
    cases.append(_case("branch_uncovered_question_detected",
                       CODE_UNCOVERED_CORE_QUESTION in uncovered_codes, True))

    # ---- F. 分支：叙事断链 ----
    broken = _deep_copy(material)
    broken["core_questions"][1]["depends_on"] = []
    broken["chapters"][1]["title"] = "Zeta Topic"
    broken["chapters"][1]["keywords"] = ["zeta"]
    broken_bundle = integrate_thesis(parse_input(broken))
    cases.append(_case("branch_chain_break_detected",
                       broken_bundle.chain_metrics["break_total"], 1))
    cases.append(_case("branch_chain_break_code",
                       any(item.code == CODE_NARRATIVE_CHAIN_BREAK
                           for item in broken_bundle.error_issues()), True))
    cases.append(_case("branch_chain_break_state",
                       broken_bundle.overall_state, STATE_NEEDS_REWORK))
    cases.append(_case("branch_chain_integrity_dropped",
                       broken_bundle.chain_metrics["chain_integrity"], 0.5))
    cases.append(_case("branch_chain_break_pair",
                       broken_bundle.chain_metrics["break_pairs"],
                       ["C1->C2"]))

    # ---- G. 分支：跨章重复内容 ----
    duplicated = _deep_copy(material)
    duplicated["chapters"][2]["body"] = duplicated["chapters"][1]["body"]
    duplicated_bundle = integrate_thesis(parse_input(duplicated))
    duplicate_kinds = {item.kind for item in duplicated_bundle.duplicates}
    cases.append(_case("branch_duplicate_chapter_detected",
                       DUPLICATE_CHAPTER in duplicate_kinds, True))
    cases.append(_case("branch_duplicate_paragraph_detected",
                       bool(duplicate_kinds & {DUPLICATE_PARAGRAPH,
                                               DUPLICATE_EXACT_PARAGRAPH}),
                       True))
    cases.append(_case("branch_duplicate_code",
                       any(item.code == CODE_DUPLICATE_CONTENT
                           for item in duplicated_bundle.error_issues()), True))
    cases.append(_case("branch_duplicate_uniqueness_below_one",
                       duplicated_bundle.duplicate_metrics["uniqueness"]
                       < 1.0, True))
    cases.append(_case("branch_duplicate_state",
                       duplicated_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- H. 分支：未发表工作未如实标注 ----
    unlabelled = _deep_copy(material)
    unlabelled["chapters"][1]["body"] = (
        "This synthetic chapter addresses core question Q2 with no "
        "disclosure marker inside the body text at all.")
    unlabelled["chapters"][1]["unpublished_note"] = ""
    unlabelled_bundle = integrate_thesis(parse_input(unlabelled))
    cases.append(_case("branch_unpublished_unlabelled_count",
                       unlabelled_bundle.unpublished_metrics[
                           "unlabelled_chapter_total"], 1))
    cases.append(_case("branch_unpublished_code",
                       any(item.code == CODE_UNPUBLISHED_LABEL_MISSING
                           for item in unlabelled_bundle.error_issues()), True))
    cases.append(_case("branch_unpublished_state",
                       unlabelled_bundle.overall_state, STATE_NEEDS_REWORK))
    note_only = _deep_copy(material)
    note_only["chapters"][1]["body"] = (
        "This synthetic chapter addresses core question Q2 without any "
        "marker word in the body.")
    note_only_bundle = integrate_thesis(parse_input(note_only))
    cases.append(_case("branch_unpublished_note_only_still_fails",
                       note_only_bundle.unpublished_metrics[
                           "unlabelled_chapter_total"], 1))

    # ---- I. 分支：致谢缺要素 ----
    missing_ack = _deep_copy(material)
    missing_ack["acknowledgements"]["elements"].pop("funding")
    missing_ack_bundle = integrate_thesis(parse_input(missing_ack))
    cases.append(_case("branch_ack_missing_count",
                       missing_ack_bundle.acknowledgement_metrics[
                           "missing_total"], 1))
    cases.append(_case("branch_ack_missing_element",
                       missing_ack_bundle.acknowledgement_metrics[
                           "missing_elements"], ["funding"]))
    cases.append(_case("branch_ack_code",
                       any(item.code == CODE_ACKNOWLEDGEMENT_ELEMENT_MISSING
                           for item in missing_ack_bundle.error_issues()),
                       True))
    cases.append(_case("branch_ack_state",
                       missing_ack_bundle.overall_state, STATE_NEEDS_REWORK))

    # ---- J. 分支：章号跳号 ----
    gap = _deep_copy(material)
    gap["chapters"][2]["number"] = "4"
    gap_bundle = integrate_thesis(parse_input(gap))
    cases.append(_case("branch_number_gap_code",
                       any(item.code == CODE_CHAPTER_NUMBER_GAP
                           for item in gap_bundle.issues), True))
    cases.append(_case("branch_number_gap_is_warning",
                       all(item.severity == SEVERITY_WARNING
                           for item in gap_bundle.warning_issues()), True))
    cases.append(_case("branch_number_gap_not_blocking",
                       gap_bundle.overall_state, STATE_INTEGRATED))

    # ---- K. 分支：补充实验分区 ----
    no_supplement = _deep_copy(material)
    no_supplement.pop("supplementary")
    no_supplement_bundle = integrate_thesis(parse_input(no_supplement))
    cases.append(_case("branch_no_supplement_sections",
                       len(no_supplement_bundle.supplementary_sections), 0))
    cases.append(_case("branch_no_supplement_meta_present",
                       no_supplement_bundle.supplementary_meta["present"],
                       False))
    supplement_without_reference = _deep_copy(material)
    supplement_without_reference["supplementary"]["sections"][0][
        "addresses_question_ids"] = []
    supplement_bundle = integrate_thesis(parse_input(supplement_without_reference))
    cases.append(_case("branch_supplement_without_reference_code",
                       any(item.code == CODE_SUPPLEMENTARY_WITHOUT_REFERENCE
                           for item in supplement_bundle.error_issues()), True))

    # ---- L. 上游可用性如实记录 ----
    upstream_available = integrate_thesis(parsed, upstream={
        "step": UPSTREAM_STEP, "available": True,
        "path": "094_supplementary_experiments/outputs/094_supplementary",
        "closure_total": 1, "reason": "",
    })
    cases.append(_case("upstream_available_no_issue",
                       any(item.code == CODE_UPSTREAM_UNAVAILABLE
                           for item in upstream_available.issues), False))
    upstream_mismatch = integrate_thesis(parsed, upstream={
        "step": UPSTREAM_STEP, "available": True,
        "path": "094_supplementary_experiments/outputs/094_supplementary",
        "closure_total": 5, "reason": "",
    })
    cases.append(_case("upstream_count_mismatch_code",
                       any(item.code == CODE_UPSTREAM_COUNT_MISMATCH
                           for item in upstream_mismatch.issues), True))
    upstream_missing = integrate_thesis(parsed, upstream={
        "step": UPSTREAM_STEP, "available": False, "path": "",
        "closure_total": 0, "reason": "artifact absent",
    })
    cases.append(_case("upstream_unavailable_code",
                       any(item.code == CODE_UPSTREAM_UNAVAILABLE
                           for item in upstream_missing.issues), True))

    # ---- M. PDF 字节结构与 xref 偏移 ----
    lines = draft_pdf_lines(bundle)
    document = build_pdf_document(
        lines, title="Synthetic Thesis On Integration",
        author="Synthetic Candidate A",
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
    cases.append(_case("pdf_has_narrative_tag",
                       NARRATIVE_TAG.encode("ascii") in document.payload, True))
    cases.append(_case("pdf_has_unpublished_tag",
                       UNPUBLISHED_TAG.encode("ascii") in document.payload,
                       True))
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
    cases.append(_case("pdf_page_count_positive", document.page_count >= 1,
                       True))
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
    cases.append(_case("pdf_layout_page_count",
                       pdf_layout_record(document, validation)["page_count"],
                       document.page_count))
    cases.append(_case("pdf_text_extractable",
                       len(extract_pdf_text(document.payload)) > 0, True))
    cases.append(_case("pdf_text_carries_title",
                       any("THESIS INTEGRATION DRAFT"
                           in line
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
                       ascii_restore(ascii_transliterate("学位论文整合稿")),
                       "学位论文整合稿"))
    cases.append(_case("pdf_date_string_format",
                       pdf_date_string("2026-11-16T10:00:00+00:00"),
                       "D:20261116100000Z"))
    cases.append(_case("split_oversized_keeps_marker_intact",
                       all(ASCII_MARKER_RE.search(piece) is not None
                           for piece in _split_oversized(
                               "[U+4E2D]" * 6, 12)
                           if piece.startswith("[U+")), True))

    # ---- N. 产物渲染 ----
    markdown = render_draft_markdown(bundle)
    cases.append(_case("markdown_has_narrative_tag",
                       NARRATIVE_TAG in markdown, True))
    cases.append(_case("markdown_has_unpublished_prefix",
                       UNPUBLISHED_LABEL_PREFIX in markdown, True))
    cases.append(_case("markdown_has_scope_statement",
                       SCOPE_STATEMENT in markdown, True))
    cases.append(_case("markdown_has_no_unresolved_marker",
                       PLACEHOLDER_RE.search(markdown) is None, True))
    cases.append(_case("markdown_contains_chapter_titles",
                       all(item.title in markdown
                           for item in bundle.chapters), True))
    ref_rows = reference_table_rows(bundle)
    cases.append(_case("reference_rows_count", len(ref_rows), 4))
    cases.append(_case("reference_rows_first_chapter",
                       ref_rows[0]["chapter_id"], "C1"))
    cases.append(_case("reference_rows_found_flag",
                       ref_rows[0]["question_found"], "1"))
    dup_rows = duplicate_rows(bundle)
    cases.append(_case("duplicate_rows_empty", len(dup_rows), 0))
    payload = render_integration_json(bundle, validation)
    cases.append(_case("json_payload_state", payload["overall_state"],
                       STATE_INTEGRATED))
    cases.append(_case("json_payload_has_spec", payload["spec"]["step"],
                       STEP_NUM))
    cases.append(_case("json_payload_block_count", len(payload) >= 30, True))
    cases.append(_case("json_payload_disclaimers",
                       len(payload["disclaimers"]) >= 5, True))
    chain_payload = render_chain_json(bundle)
    cases.append(_case("chain_json_node_count", len(chain_payload["nodes"]),
                       4))
    cases.append(_case("chain_json_adjacency_count",
                       len(chain_payload["adjacency"]), 2))
    cases.append(_case("chain_json_problem_edge_count",
                       len(chain_payload["problem_edges"]), 2))
    cases.append(_case("chain_json_has_metrics",
                       "chain_integrity" in chain_payload["metrics"], True))
    cases.append(_case("selftest_payload_counts",
                       render_self_test_payload(
                           [{"name": "x", "passed": True, "actual": 1,
                             "expected": 1}])["passed"], 1))
    cases.append(_case("pdf_lines_contain_key_facts",
                       all(token in "\n".join(lines) for token in
                           (NARRATIVE_TAG, "C1", "Q1")), True))
    cases.append(_case("pdf_lines_carry_sections",
                       sum(1 for line in lines
                           if line.startswith(PDF_SECTION_MARKER)) >= 6, True))
    return cases


# ---------------------------------------------------------------------------
# 17. 步骤类
# ---------------------------------------------------------------------------


class Step097(Step):
    """097 thesis_integration：学位论文整合（叙事统一、回指核对、去重、致谢）。"""

    SPEC_NUM = 97  # 与 steps_data.py 的 num=97 对应（审计按字面量校验）
    requires_human = True
    description = (
        "把散落的论文式章节整合为学位论文整合稿，并把它变成可复算的核对："
        "按核心问题清单建立「章节 → 章节」的相邻承接关系与跨章问题继承边，"
        "相邻关系存在缺口即判为叙事断链；要求每一章都回指至少一个已登记的"
        "核心问题，悬空回指与未覆盖的核心问题逐条登记；以字符 n-gram 的 "
        "Jaccard 相似度做章级近重复检测、以段落词元包含度做重复段落检测，"
        "命中即要求去重；核对未发表类章节是否带可见标注词与未发表说明；"
        "核对致谢是否覆盖必需要素；读取上游 094 补充实验并把可用性如实"
        "记录。输出合法 PDF 1.4 整合稿、中文全文、结构化 JSON、叙事链图 "
        "JSON、章节回指表 CSV 与重复内容明细 CSV。"
        "本步只做结构层核对，不评价学术贡献、不代写结论、不代签致谢。")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.parsed: dict[str, Any] = {}
        self.bundle: IntegrationBundle | None = None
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
            "keyword_bridge_threshold": _as_float(self.ctx.config_value(
                "thesis_keyword_bridge_threshold",
                DEFAULT_KEYWORD_BRIDGE_THRESHOLD),
                DEFAULT_KEYWORD_BRIDGE_THRESHOLD),
            "chapter_similarity_threshold": _as_float(self.ctx.config_value(
                "thesis_chapter_similarity_threshold",
                DEFAULT_CHAPTER_SIMILARITY_THRESHOLD),
                DEFAULT_CHAPTER_SIMILARITY_THRESHOLD),
            "paragraph_similarity_threshold": _as_float(self.ctx.config_value(
                "thesis_paragraph_similarity_threshold",
                DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD),
                DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD),
            "duplicate_shingle_size": _as_int(self.ctx.config_value(
                "thesis_duplicate_shingle_size", DEFAULT_SHINGLE_SIZE),
                DEFAULT_SHINGLE_SIZE),
            "unpublished_label_markers": _as_text_list(self.ctx.config_value(
                "thesis_unpublished_label_markers")) or
                list(DEFAULT_UNPUBLISHED_LABEL_MARKERS),
            "acknowledgement_elements": _as_text_list(self.ctx.config_value(
                "thesis_acknowledgement_elements")) or
                list(DEFAULT_ACKNOWLEDGEMENT_ELEMENTS),
        }

    def run(self) -> StepResult:
        """装载 → 整合计算 → 写产物。"""
        self.ctx.event("load_input", name=INPUT_NAME, requires_human=True,
                       upstreams=[UPSTREAM_STEP])
        payload = load_input(self.ctx)
        self.upstream = read_upstream(self.ctx)
        self.parsed = parse_input(payload)
        data_origin = (DATA_ORIGIN_SELFTEST if self.ctx.is_selftest
                       else DATA_ORIGIN_REAL)
        self.bundle = integrate_thesis(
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
            raise PDFBuildError("整合结果未生成，拒绝写出空产物")
        store = self.store

        lines = draft_pdf_lines(bundle)
        self.document = build_pdf_document(
            lines,
            title=bundle.thesis_title or "Thesis integration draft",
            author=bundle.candidate or "unrecorded candidate",
            creation_date=bundle.generated_at,
            line_width=int(self.ctx.config_value(
                "thesis_pdf_line_width", PDF_LINE_WIDTH)),
            lines_per_page=int(self.ctx.config_value(
                "thesis_pdf_lines_per_page", PDF_LINES_PER_PAGE)),
            font_size=int(self.ctx.config_value(
                "thesis_pdf_font_size", PDF_FONT_SIZE)),
            leading=int(self.ctx.config_value(
                "thesis_pdf_leading", PDF_LEADING)),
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
                                        render_draft_markdown(bundle)))
        written.append(store.write_json(
            ARTIFACT_JSON, render_integration_json(bundle, self.pdf_validation)))
        written.append(store.write_json(ARTIFACT_CHAIN_JSON,
                                        render_chain_json(bundle)))
        written.append(store.write_csv(
            ARTIFACT_REF_CSV, reference_table_rows(bundle),
            ("chapter_number", "chapter_id", "chapter_title", "question_id",
             "question_statement", "question_found", "marker_in_body",
             "publication_status", "detail")))
        written.append(store.write_csv(
            ARTIFACT_DUP_CSV, duplicate_rows(bundle),
            ("finding_id", "kind", "left_chapter", "right_chapter",
             "similarity", "left_locator", "right_locator", "detail")))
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
                "thesis_title": bundle.thesis_title,
                "chapter_total": len(bundle.chapters),
                "supplementary_total": len(bundle.supplementary_sections),
                "core_question_total": len(bundle.questions),
                "binding_total": len(bundle.bindings),
                "resolved_binding_total":
                    bundle.reference_metrics["resolved_binding_total"],
                "dangling_binding_total":
                    bundle.reference_metrics["dangling_binding_total"],
                "reference_rate": bundle.reference_metrics["reference_rate"],
                "transition_total": bundle.chain_metrics["transition_total"],
                "linked_transition_total":
                    bundle.chain_metrics["linked_transition_total"],
                "chain_break_total": bundle.chain_metrics["break_total"],
                "chain_integrity": bundle.chain_metrics["chain_integrity"],
                "problem_edge_total": len(bundle.problem_edges),
                "duplicate_finding_total": len(bundle.duplicates),
                "chapter_pair_total":
                    bundle.duplicate_metrics["chapter_pair_total"],
                "chapter_pair_flagged":
                    bundle.duplicate_metrics["chapter_pair_flagged"],
                "paragraph_hit_total":
                    bundle.duplicate_metrics["paragraph_hit_total"],
                "uniqueness": bundle.duplicate_metrics["uniqueness"],
                "unpublished_chapter_total":
                    bundle.unpublished_metrics["unpublished_chapter_total"],
                "labelled_chapter_total":
                    bundle.unpublished_metrics["labelled_chapter_total"],
                "unlabelled_chapter_total":
                    bundle.unpublished_metrics["unlabelled_chapter_total"],
                "acknowledgement_missing_total":
                    bundle.acknowledgement_metrics["missing_total"],
                "acknowledgement_completeness":
                    bundle.acknowledgement_metrics["completeness"],
                "error_issue_total": len(bundle.error_issues()),
                "warning_issue_total": len(bundle.warning_issues()),
                "narrative_score": bundle.narrative_score,
                "upstream_available": bool(self.upstream.get("available")),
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
            note=("学位论文整合稿只做结构层核对：每章回指核心问题、相邻章节"
                  "的承接链、跨章重复内容、未发表工作标注与致谢要素齐备性"
                  "全部由输入材料与上游产物复算得到；不评价学术贡献、"
                  "不代写研究结论、不代签致谢。上游 094 补充实验缺失时"
                  "如实记为不可用，不以任何方式推断其内容。"),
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
        chain_payload = self._read_json(ARTIFACT_CHAIN_JSON)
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

        recomputed_bundle = integrate_thesis(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        report["checks"].append({
            "name": "integration_recomputed_matches",
            "ok": (recomputed_bundle.narrative_score == bundle.narrative_score
                   and recomputed_bundle.chain_metrics["break_total"]
                   == bundle.chain_metrics["break_total"]
                   and recomputed_bundle.reference_metrics["reference_rate"]
                   == bundle.reference_metrics["reference_rate"]
                   and len(recomputed_bundle.duplicates)
                   == len(bundle.duplicates)
                   and recomputed_bundle.overall_state
                   == bundle.overall_state),
            "detail": "从磁盘材料重新计算的整合结论与内存结果一致",
        })

        stored_chain = _as_mapping(payload.get("chain_metrics"))
        report["checks"].append({
            "name": "chain_metrics_match",
            "ok": (_as_int(stored_chain.get("break_total"), -1)
                   == bundle.chain_metrics["break_total"]
                   and _round(_as_float(
                       stored_chain.get("chain_integrity"), -1.0))
                   == bundle.chain_metrics["chain_integrity"]),
            "detail": (f"断链数 {stored_chain.get('break_total')}，"
                       f"链完整度 {stored_chain.get('chain_integrity')}"),
        })

        report["checks"].append({
            "name": "pdf_bytes_valid_on_disk",
            "ok": bool(pdf_checks.get("all_ok")),
            "detail": (f"磁盘上的 PDF 字节结构校验 all_ok="
                       f"{pdf_checks.get('all_ok')}"),
        })

        report["checks"].append({
            "name": "markdown_carries_declarations",
            "ok": (NARRATIVE_TAG in markdown and DUPLICATE_TAG in markdown
                   and UNPUBLISHED_TAG in markdown
                   and ACKNOWLEDGEMENT_TAG in markdown),
            "detail": "中文全文含全部机器可检索核对标记",
        })

        try:
            ref_rows = io.read_csv(self.store.resolve(ARTIFACT_REF_CSV))
        except (FileNotFoundError, OSError, ValueError):
            ref_rows = []
        report["checks"].append({
            "name": "reference_csv_row_count_matches",
            "ok": len(ref_rows) == len(bundle.bindings),
            "detail": (f"回指表 {len(ref_rows)} 行 / 绑定 {len(bundle.bindings)} 条"),
        })

        try:
            dup_rows = io.read_csv(self.store.resolve(ARTIFACT_DUP_CSV))
        except (FileNotFoundError, OSError, ValueError):
            dup_rows = []
        report["checks"].append({
            "name": "duplicate_csv_row_count_matches",
            "ok": len(dup_rows) == len(bundle.duplicates),
            "detail": (f"重复明细 {len(dup_rows)} 行 / 命中 "
                       f"{len(bundle.duplicates)} 条"),
        })

        report["checks"].append({
            "name": "chain_json_adjacency_matches",
            "ok": (len(_as_sequence(chain_payload.get("adjacency")))
                   == len(bundle.transitions)
                   and len(_as_sequence(chain_payload.get("problem_edges")))
                   == len(bundle.problem_edges)),
            "detail": "叙事链图 JSON 的边数与重新计算一致",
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
                          detail="整合结果未生成，无法核对产物",
                          evidence=ARTIFACT_MAIN)]
        payload = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        chain_payload = self._read_json(ARTIFACT_CHAIN_JSON)
        chain_metrics = _as_mapping(payload.get("chain_metrics"))
        reference_metrics = _as_mapping(payload.get("reference_metrics"))
        duplicate_metrics = _as_mapping(payload.get("duplicate_metrics"))
        unpublished_metrics = _as_mapping(payload.get("unpublished_metrics"))
        acknowledgement_metrics = _as_mapping(
            payload.get("acknowledgement_metrics"))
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
            name="thesis_pdf_exists_and_is_pdf",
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

        # 4. PDF 页数与内容流数量一致
        checks.append(Check(
            name="pdf_page_count_consistent",
            passed=(_as_int(pdf_checks.get("page_count_declared"), -1)
                    == _as_int(pdf_checks.get("stream_count"), -2)
                    and _as_int(pdf_checks.get("page_count_declared"), -3)
                    >= 1),
            detail=(f"PDF 内声明页数 {pdf_checks.get('page_count_declared')}，"
                    f"内容流 {pdf_checks.get('stream_count')} 个"),
            evidence=ARTIFACT_MAIN))

        # 5. 中文全文伴随文件存在且含全部核对标记
        checks.append(Check(
            name="companion_markdown_with_declarations",
            passed=(bool(markdown) and NARRATIVE_TAG in markdown
                    and DUPLICATE_TAG in markdown
                    and UNPUBLISHED_TAG in markdown
                    and ACKNOWLEDGEMENT_TAG in markdown
                    and SUPPLEMENT_TAG in markdown),
            detail=(f"同名 .md {len(markdown)} 字符，含全部机器标记="
                    f"{NARRATIVE_TAG in markdown and DUPLICATE_TAG in markdown}"),
            evidence=ARTIFACT_MD))

        # 6. 结构化整合报告可读且含关键区块
        required_blocks = ("core_questions", "chapters", "supplementary_sections",
                           "reference_bindings", "chain_transitions",
                           "problem_edges", "duplicate_findings", "issues",
                           "acknowledgements", "reference_metrics",
                           "chain_metrics", "duplicate_metrics",
                           "unpublished_metrics", "acknowledgement_metrics",
                           "upstream", "pdf_validation", "disclaimers")
        missing_blocks = [block for block in required_blocks
                          if block not in payload]
        checks.append(Check(
            name="structured_report_complete",
            passed=(not missing_blocks and bool(payload.get("fingerprint"))),
            detail=(f"结构化报告区块 {len(required_blocks) - len(missing_blocks)}"
                    f"/{len(required_blocks)} 齐备，缺失 {missing_blocks}"),
            evidence=ARTIFACT_JSON))

        # 7. 每章都回指已登记的核心问题（重新计算）
        recomputed = integrate_thesis(
            self.parsed, upstream=self.upstream, config=self._settings(),
            generated_at=bundle.generated_at, mode=bundle.mode,
            data_origin=bundle.data_origin)
        checks.append(Check(
            name="every_chapter_addresses_registered_core_question",
            passed=(_as_int(reference_metrics.get("chapter_total"), -1)
                    == len(bundle.chapters)
                    and _as_int(reference_metrics.get("dangling_binding_total"),
                                -1) == 0
                    and _as_int(reference_metrics.get(
                        "chapter_with_reference_total"), -1)
                    == len(bundle.chapters)),
            detail=(f"章节 {reference_metrics.get('chapter_total')} 章，"
                    f"全部回指已登记核心问题="
                    f"{_as_int(reference_metrics.get('chapter_with_reference_total'), -1)}"
                    f"，悬空回指 "
                    f"{reference_metrics.get('dangling_binding_total')}"),
            evidence=ARTIFACT_REF_CSV))

        # 8. 回指表 CSV 行数与绑定条数一致
        try:
            ref_rows = io.read_csv(self.store.resolve(ARTIFACT_REF_CSV))
        except (FileNotFoundError, OSError, ValueError):
            ref_rows = []
        csv_found = sum(1 for row in ref_rows
                        if row.get("question_found") == "1")
        # 回指表同时登记正文各章与补充实验章节的绑定，因此这里按
        # bundle.bindings 全量复算；正文口径再与 reference_metrics 交叉核对。
        bindings_found = sum(1 for item in bundle.bindings
                             if item.question_found)
        manuscript_ids = {item.chapter_id for item in bundle.chapters}
        manuscript_found = sum(1 for item in bundle.bindings
                               if item.question_found
                               and item.chapter_id in manuscript_ids)
        checks.append(Check(
            name="reference_table_csv_matches_bindings",
            passed=(len(ref_rows) == len(bundle.bindings)
                    and csv_found == bindings_found
                    and manuscript_found == _as_int(
                        reference_metrics.get("resolved_binding_total"), -1)),
            detail=(f"回指表 CSV {len(ref_rows)} 行 / 绑定 {len(bundle.bindings)} 条，"
                    f"问题已登记 {csv_found} 条（正文口径 {manuscript_found} 条）"),
            evidence=ARTIFACT_REF_CSV))

        # 9. 叙事链无断链（重新计算与产物一致）
        checks.append(Check(
            name="narrative_chain_has_no_break",
            passed=(recomputed.chain_metrics["break_total"] == 0
                    and _as_int(chain_metrics.get("break_total"), -1) == 0
                    and _as_int(chain_metrics.get("linked_transition_total"), -1)
                    == _as_int(chain_metrics.get("transition_total"), -2)
                    and _round(_as_float(chain_metrics.get("chain_integrity"),
                                         -1.0)) == 1.0),
            detail=(f"相邻承接 {chain_metrics.get('transition_total')} 条，"
                    f"连通 {chain_metrics.get('linked_transition_total')} 条，"
                    f"断链 {chain_metrics.get('break_total')} 条，"
                    f"链完整度 {chain_metrics.get('chain_integrity')}"),
            evidence=ARTIFACT_CHAIN_JSON))

        # 10. 叙事链图 JSON 与重新计算的边一致
        adjacency = [_as_mapping(item) for item
                     in _as_sequence(chain_payload.get("adjacency"))]
        edges = [_as_mapping(item) for item
                 in _as_sequence(chain_payload.get("problem_edges"))]
        recomputed_transitions, recomputed_edges = build_narrative_chain(
            bundle.chapters, bundle.questions,
            keyword_threshold=_as_float(self._settings()[
                "keyword_bridge_threshold"],
                DEFAULT_KEYWORD_BRIDGE_THRESHOLD))
        checks.append(Check(
            name="narrative_chain_json_matches_recomputation",
            passed=(len(adjacency) == len(recomputed_transitions)
                    and len(edges) == len(recomputed_edges)
                    and [item.get("from_chapter") for item in adjacency]
                    == [item.from_chapter
                       for item in recomputed_transitions]
                    and [item.get("relation") for item in adjacency]
                    == [item.relation for item in recomputed_transitions]),
            detail=(f"链图相邻边 {len(adjacency)} 条 / 重算 "
                    f"{len(recomputed_transitions)} 条；问题继承边 "
                    f"{len(edges)} / {len(recomputed_edges)}"),
            evidence=ARTIFACT_CHAIN_JSON))

        # 11. 不是论文拼盘：跨章重复内容已复算且为空
        recomputed_duplicates, recomputed_dup_metrics = detect_duplicates(
            bundle.chapters,
            chapter_threshold=_as_float(self._settings()[
                "chapter_similarity_threshold"],
                DEFAULT_CHAPTER_SIMILARITY_THRESHOLD),
            paragraph_threshold=_as_float(self._settings()[
                "paragraph_similarity_threshold"],
                DEFAULT_PARAGRAPH_SIMILARITY_THRESHOLD),
            shingle_size=_as_int(self._settings()["duplicate_shingle_size"],
                                 DEFAULT_SHINGLE_SIZE))
        checks.append(Check(
            name="no_cross_chapter_duplicate_content",
            passed=(len(recomputed_duplicates) == 0
                    and _as_int(duplicate_metrics.get("duplicate_finding_total"),
                                -1) == 0
                    and _as_int(duplicate_metrics.get("chapter_pair_flagged"),
                                -1) == 0
                    and _as_int(duplicate_metrics.get("paragraph_hit_total"),
                                -1) == 0
                    and len(bundle.duplicates) == 0),
            detail=(f"章对 {recomputed_dup_metrics['chapter_pair_total']} 对，"
                    f"近重复章对 {recomputed_dup_metrics['chapter_pair_flagged']}，"
                    f"重复段落 {recomputed_dup_metrics['paragraph_hit_total']}，"
                    f"唯一性 {recomputed_dup_metrics['uniqueness']}"),
            evidence=ARTIFACT_DUP_CSV))

        # 12. 未发表工作如实标注
        checks.append(Check(
            name="unpublished_work_labelled_truthfully",
            passed=(_as_int(unpublished_metrics.get(
                "unpublished_chapter_total"), -1)
                == _as_int(unpublished_metrics.get("labelled_chapter_total"),
                           -2)
                and _as_int(unpublished_metrics.get(
                    "unlabelled_chapter_total"), -1) == 0
                and UNPUBLISHED_LABEL_PREFIX in markdown),
            detail=(f"未发表类章节 {unpublished_metrics.get('unpublished_chapter_total')}，"
                    f"已如实标注 {unpublished_metrics.get('labelled_chapter_total')}，"
                    f"未标注 {unpublished_metrics.get('unlabelled_chapter_total')}"),
            evidence=ARTIFACT_MD))

        # 13. 致谢要素齐全
        checks.append(Check(
            name="acknowledgement_elements_complete",
            passed=(_as_int(acknowledgement_metrics.get("missing_total"), -1) == 0
                    and _as_int(acknowledgement_metrics.get("present_total"), -1)
                    == _as_int(acknowledgement_metrics.get("required_total"), -2)
                    and _round(_as_float(
                        acknowledgement_metrics.get("completeness"), -1.0))
                    == 1.0),
            detail=(f"必需要素 {acknowledgement_metrics.get('required_total')} 项，"
                    f"齐备 {acknowledgement_metrics.get('present_total')} 项，"
                    f"缺失 {acknowledgement_metrics.get('missing_elements')}"),
            evidence=ARTIFACT_MD))

        # 14. 补充实验：上游可用性如实记录且章节已并入
        upstream_available = bool(self.upstream.get("available"))
        stored_upstream = _as_mapping(payload.get("upstream"))
        checks.append(Check(
            name="upstream_supplement_availability_recorded",
            passed=(upstream_available
                    == _as_bool(stored_upstream.get("available"))
                    and (upstream_available
                         or bool(_as_text(stored_upstream.get("reason"))))
                    and len(bundle.all_chapters())
                    == len(bundle.chapters) + len(bundle.supplementary_sections)),
            detail=(f"上游 094 可用={upstream_available}，"
                    f"补入补充章节 {len(bundle.supplementary_sections)} 节，"
                    f"不可用原因已记录="
                    f"{bool(_as_text(stored_upstream.get('reason')))}"),
            evidence=ARTIFACT_JSON))

        # 15. 补充实验章节同样回指核心问题
        supplementary_bindings = build_reference_bindings(
            bundle.supplementary_sections, bundle.questions)
        checks.append(Check(
            name="supplementary_sections_address_core_questions",
            passed=(all(item.addresses_question_ids
                        for item in bundle.supplementary_sections)
                    and all(item.question_found
                            for item in supplementary_bindings)),
            detail=(f"补充章节 {len(bundle.supplementary_sections)} 节，"
                    f"回指绑定 {len(supplementary_bindings)} 条，"
                    f"全部指向已登记问题="
                    f"{all(item.question_found for item in supplementary_bindings)}"),
            evidence=ARTIFACT_REF_CSV))

        # 16. 叙事统一度可复算
        recomputed_score = compute_narrative_score(
            recomputed.reference_metrics["reference_rate"],
            recomputed.chain_metrics["chain_integrity"],
            recomputed.duplicate_metrics["uniqueness"])
        checks.append(Check(
            name="narrative_score_recomputed_matches",
            passed=(recomputed_score == bundle.narrative_score
                    and _round(_as_float(payload.get("narrative_score"),
                                         -1.0)) == bundle.narrative_score),
            detail=(f"重新计算的叙事统一度 {recomputed_score}，"
                    f"产物记录 {bundle.narrative_score}"),
            evidence=ARTIFACT_JSON))

        # 17. 总体状态与分项结论自洽
        checks.append(Check(
            name="overall_state_consistent_with_components",
            passed=(bundle.overall_state
                    == (STATE_INTEGRATED if not bundle.error_issues()
                        else STATE_NEEDS_REWORK)
                    and _as_text(payload.get("overall_state"))
                    == bundle.overall_state),
            detail=(f"产物记录的总体状态 {bundle.overall_state}；"
                    f"阻断性问题 {len(bundle.error_issues())} 条，"
                    f"提示 {len(bundle.warning_issues())} 条"),
            evidence=ARTIFACT_JSON))

        # 18. 核验记录与内嵌自测已写出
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

        # 19. 磁盘复算一致
        recomputed_report = _as_mapping(self.recomputed)
        checks.append(Check(
            name="artifacts_recomputed_from_disk_consistent",
            passed=_as_bool(recomputed_report.get("consistent")),
            detail=(f"磁盘复算 {len(_as_sequence(recomputed_report.get('checks')))} "
                    f"项，一致={recomputed_report.get('consistent')}"),
            evidence=ARTIFACT_VERIFICATION))

        # 20. 声明与边界在产物中可检索
        checks.append(Check(
            name="scope_statements_declared_in_artifacts",
            passed=(SCOPE_STATEMENT in markdown
                    and SCOPE_STATEMENT in _as_text(
                        payload.get("scope_statement"))
                    and len(_as_text_list(payload.get("disclaimers"))) >= 5),
            detail=(f"边界声明在中文全文与结构化报告中均出现，"
                    f"声明条目 {len(_as_text_list(payload.get('disclaimers')))} 条"),
            evidence=ARTIFACT_JSON))

        # 21. 重复内容明细表与命中条数一致
        try:
            dup_rows = io.read_csv(self.store.resolve(ARTIFACT_DUP_CSV))
        except (FileNotFoundError, OSError, ValueError):
            dup_rows = []
        checks.append(Check(
            name="duplicate_csv_matches_findings",
            passed=(len(dup_rows) == len(bundle.duplicates)
                    and len(dup_rows) == _as_int(
                        duplicate_metrics.get("duplicate_finding_total"), -1)),
            detail=(f"重复明细 CSV {len(dup_rows)} 行 / 命中 "
                    f"{len(bundle.duplicates)} 条"),
            evidence=ARTIFACT_DUP_CSV))
        return checks


# ---------------------------------------------------------------------------
# 18. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 097 thesis_integration：学位论文整合与结构层核对")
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


STEP_CLASS = Step097


if __name__ == "__main__":
    _sys.exit(main())






