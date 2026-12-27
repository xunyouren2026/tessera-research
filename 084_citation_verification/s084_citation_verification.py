# -*- coding: utf-8 -*-
"""步骤 084/100 · citation_verification（逐条核查引用真实性与支持度）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=84 记录，本模块不另写一套规格。
    职责  : 逐条核查引用真实性与支持度
    输入  : 082 参考文献（本步另需研究者录入的题录 + 正文引用上下文）
    输出  : 引用核查报告
    产物  : outputs/084_citation_check.json
    验收  : 每条引用有存在性+支持度结论；格式错误/不支持项列修订清单
    关联  : researchkit A3（citation.verify）/ K4（citation.context）

本模块把"引用核查"拆成**可复算的多维规则计算**，而不是用一句"已核实"糊过去。
四个维度全部由输入字段算出，任何一个分数都能在产物里重算：

    1. 存在性核查（offline, metadata-only）
       - DOI 规范化与格式校验：剥掉 ``https://doi.org/`` / ``doi:`` 前缀后，
         要求 ``10.<注册码 4-9 位数字>/<后缀>``；后缀不得为空、不得含空白、
         括号必须成对；同一 DOI 在题录中出现两次记为记录冲突。
       - 必填字段完整性：作者、标题、年份、期刊（期刊类文献）逐项判定，
         缺失按严重度写入字段问题清单。
       - 年份合理性：年份必须是整数且落在策略给定的 ``[year_min, year_max]``；
         年份写成字符串、超出上限（未来年）、早于下限都单列。
       - 作者格式：识别"姓 + 首字母"、中文姓名、机构名、无法归类四类；
         无法归类或带 ``et al`` 时给格式提示（不阻断，但列修订）。
       - **明确声明**：``network_checked = false``。本地规则只说明"元数据自洽"，
         不等于文献在现实世界存在；产物中固定写明"未联网核验"。

    2. 支持度核查（claim vs 文献证据文本）
       - 证据文本 = 标题 + 摘要 + 关键词（由输入给出），不做任何外部补全。
       - 词元覆盖率：正文声称被切成的词元有多少比例出现在证据文本里。
       - IDF 加权覆盖率：用本次题录集合现算文档频率，罕见词权重高、常见词
         权重低；完全没出现在任何题录里的词元取最大权重，从而压低虚高覆盖率。
       - 最长公共子序列（字符级）比率：``2*LCS/(len_a+len_b)``，抓连续表述。
       - 综合分 = 0.55*加权覆盖 + 0.25*覆盖 + 0.20*LCS 比率；按策略阈值判为
         ``supports`` / ``weak_support`` / ``unsupported``；声称或证据为空时
         判 ``undetermined``（无法判断），绝不硬判支持。

    3. 断章取义检查（K4）
       - 方向词表给声称与证据各自算"净方向"（增益词 - 削减词的计数差）。
       - 两者净方向相反、且共享的内容锚点（去掉方向词/否定词后的共同词元）
         达到策略下限时，判 ``contradicts`` 并把该引用列入阻断修订。
       - 否定极性分歧（一方有否定词、另一方没有）不直接判矛盾，只提示，
         并把原本的 ``supports`` 降级为 ``weak_support``，避免过度判定。

    4. 正文—题录一致性
       - 每条正文引用必须能解析到题录（否则 ``citation_dangling``）；
       - 引用句中必须真的出现该引用键（否则 ``citation_marker_absent``）；
       - 题录条目必须至少被引用一次（否则 ``reference_uncited``）；
       - 同键同句重复、首次出现次序与题录编号不一致，各单列提示。

逐条输出（验收要求）：每条题录都有存在性结论 + 支持度结论（未被引用时记为
``not_cited``，不是"支持"）；每条正文引用都有支持度结论（题录缺失时记
``undetermined`` 并注明原因）。格式错误、弱支持、不支持、断章取义、悬空引用、
未被引用统一进入修订清单，附建议动作。

产物（全部由结构化结果驱动，程序不新增研究句子）：
    * ``084_citation_check.json``：主产物，含口径声明、策略、题录、引用、问题、
      修订清单、统计、约束实测、IDF 表、上游对照与指纹；
    * ``084_citation_check.md``：人读报告，分节列出存在性、支持度、修订清单；
    * ``084_revision_list.csv``：修订清单（目标 / 代码 / 严重度 / 说明 / 动作）；
    * ``084_citation_details.csv``：逐条引用明细（分数、覆盖率、锚点、判定）；
    * ``084_self_test.json`` / ``084_verification.json``：自测与核验记录。

它明确不做、也绝不伪装做的事：
    * **不联网核验**（本环境无网）：不调用 Crossref / DOI resolver / 任何网络库，
      不写"已核实存在"；产物固定带 ``network_checked=false`` 与中文声明。
    * 不替作者判断文献主张：支持度是"声称词元与题录证据文本的重合度 + 方向是否
      相反"的规则判定，属于筛查，不是同行评议；证据文本缺失时判"无法判断"。
    * 不伪造上游：082 只做可选读取（其 ``082_references.csv``），读不到就记
      ``available=false`` 与原因，不编造对照结果。
    * 不把自检合成材料当研究证据：自检模式产物带 SYNTHETIC 声明；
      真实模式缺输入由框架抛 ``EvidenceError`` 阻塞，不生成替代数据。
    * 不修改、不"修好"输入题录：只报告问题与建议动作，改正由作者完成。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：
    python 084_citation_verification/s084_citation_verification.py --self-test
    python 084_citation_verification/s084_citation_verification.py --selftest
    python -m research_agent run 084 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（084_citation_verification/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
# 缺输入一律由框架抛 EvidenceError；此导入保持与其他步骤一致的契约。
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、受控枚举、编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 84
SLUG = "citation_verification"

INPUT_NAME = "084_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_JSON = spec_of(STEP_NUM).artifact_rel        # 084_citation_check.json
ARTIFACT_MD = "084_citation_check.md"                 # 人读报告
ARTIFACT_REVISIONS = "084_revision_list.csv"          # 修订清单
ARTIFACT_DETAILS = "084_citation_details.csv"         # 逐条引用明细
ARTIFACT_SELFTEST = "084_self_test.json"              # 内嵌自测记录
ARTIFACT_VERIFICATION = "084_verification.json"       # 核验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：规格声明输入来自 082 的参考文献；只做可选读取，缺失不算失败。
UPSTREAM_STEP = 82
UPSTREAM_LABEL = "full_draft_v1"
UPSTREAM_REFERENCES_FILE = "082_references.csv"

# 核查口径：本步只能做离线元数据规则核查。
VERIFICATION_SCOPE = "offline_metadata_rules_only"
NETWORK_STATEMENT = ("未联网核验：环境无网络，本报告只用本地规则检查 DOI 格式、"
                     "字段完整性与正文—题录一致性；不构成文献存在性的外部确认")

# 存在性结论（注意：没有一个取值声称"已在现实世界核实存在"）。
EXIST_LOCAL_CONSISTENT = "local_metadata_consistent"
EXIST_INCOMPLETE = "local_metadata_incomplete"
EXIST_IDENTIFIER_MALFORMED = "identifier_malformed"
EXIST_IDENTIFIER_ABSENT = "identifier_absent"
EXIST_RECORD_CONFLICT = "record_conflict"
EXIST_YEAR_IMPLAUSIBLE = "year_implausible"
EXISTENCE_VERDICTS: tuple[str, ...] = (
    EXIST_LOCAL_CONSISTENT,
    EXIST_INCOMPLETE,
    EXIST_IDENTIFIER_MALFORMED,
    EXIST_IDENTIFIER_ABSENT,
    EXIST_RECORD_CONFLICT,
    EXIST_YEAR_IMPLAUSIBLE,
)
EXISTENCE_LABELS: dict[str, str] = {
    EXIST_LOCAL_CONSISTENT: "本地元数据自洽（未联网核验）",
    EXIST_INCOMPLETE: "元数据不完整",
    EXIST_IDENTIFIER_MALFORMED: "标识符格式错误",
    EXIST_IDENTIFIER_ABSENT: "缺少可解析标识符",
    EXIST_RECORD_CONFLICT: "题录记录冲突",
    EXIST_YEAR_IMPLAUSIBLE: "年份不合理",
}

# 支持度结论。
SUPPORT_SUPPORTS = "supports"
SUPPORT_WEAK = "weak_support"
SUPPORT_UNSUPPORTED = "unsupported"
SUPPORT_UNDETERMINED = "undetermined"
SUPPORT_CONTRADICTS = "contradicts"
SUPPORT_NOT_CITED = "not_cited"
SUPPORT_VERDICTS: tuple[str, ...] = (
    SUPPORT_SUPPORTS,
    SUPPORT_WEAK,
    SUPPORT_UNSUPPORTED,
    SUPPORT_UNDETERMINED,
    SUPPORT_CONTRADICTS,
)
REFERENCE_SUPPORT_VERDICTS: tuple[str, ...] = SUPPORT_VERDICTS + (SUPPORT_NOT_CITED,)
SUPPORT_LABELS: dict[str, str] = {
    SUPPORT_SUPPORTS: "支持",
    SUPPORT_WEAK: "弱支持",
    SUPPORT_UNSUPPORTED: "不支持",
    SUPPORT_UNDETERMINED: "无法判断",
    SUPPORT_CONTRADICTS: "方向相反（断章取义）",
    SUPPORT_NOT_CITED: "未被正文引用",
}

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"
SEVERITY_ORDER = {SEVERITY_ERROR: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}
SEVERITY_SET = frozenset(SEVERITY_ORDER)

TARGET_REFERENCE = "reference"
TARGET_CITATION = "citation"
TARGET_GLOBAL = "global"
TARGET_SET = frozenset({TARGET_REFERENCE, TARGET_CITATION, TARGET_GLOBAL})

# 全部问题代码：用于产物自检与渲染图例，新增代码必须登记在此。
ISSUE_CODES: tuple[str, ...] = (
    "key_missing",
    "key_malformed",
    "key_duplicate",
    "doi_missing",
    "doi_malformed",
    "doi_whitespace",
    "doi_duplicate",
    "authors_missing",
    "author_style",
    "title_missing",
    "title_style",
    "year_missing",
    "year_type",
    "year_future",
    "year_below_range",
    "journal_missing",
    "volume_missing",
    "pages_missing",
    "page_format",
    "page_order",
    "ref_type_unknown",
    "field_order_mismatch",
    "citation_dangling",
    "citation_marker_absent",
    "citation_duplicate",
    "citation_unsupported",
    "citation_weak",
    "citation_out_of_context",
    "citation_undetermined",
    "citation_polarity",
    "citation_order_mismatch",
    "reference_uncited",
    "upstream_reference_missing",
    "upstream_doi_mismatch",
    "upstream_unavailable",
    "no_network_verification",
)
ISSUE_CODE_SET = frozenset(ISSUE_CODES)

# 不进入修订清单的全局说明项（它们描述口径，不是待改的题录缺陷）。
REVISION_EXCLUDED_CODES = frozenset({"no_network_verification",
                                     "upstream_unavailable"})

# 规范化字段名（题录字段顺序检查用）。
CANONICAL_FIELD_ORDER: tuple[str, ...] = (
    "authors", "year", "title", "journal", "volume", "pages", "doi",
)
FIELD_LABELS: dict[str, str] = {
    "authors": "作者",
    "year": "年份",
    "title": "标题",
    "journal": "期刊",
    "volume": "卷",
    "pages": "页码",
    "doi": "DOI",
    "key": "引用键",
    "abstract": "摘要",
}

# 支持度打分权重（方法学参数，可被输入策略覆盖）。
DEFAULT_WEIGHT_WEIGHTED = 0.55
DEFAULT_WEIGHT_COVERAGE = 0.25
DEFAULT_WEIGHT_LCS = 0.20

# ---------------------------------------------------------------------------
# 编译期正则
# ---------------------------------------------------------------------------

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
DOI_PREFIX_PATTERN = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*|DOI\s*:\s*)", re.IGNORECASE)
KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:\-]{0,63}$")
YEAR_TOKEN_RE = re.compile(r"^(1[89][0-9]{2}|20[0-9]{2})$")
PAGE_RANGE_RE = re.compile(
    r"^(?P<low>[0-9]{1,6})\s*[-–—~]\s*(?P<high>[0-9]{1,6})$")
PAGE_SINGLE_RE = re.compile(r"^[0-9]{1,6}$")
PAGE_ARTICLE_RE = re.compile(r"^(?:e|E)[0-9]{3,8}$")

CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
CJK_RUN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
DIGIT_GROUP_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
WHITESPACE_RE = re.compile(r"\s+")
PUNCT_RE = re.compile(
    r"[\s，,。；;：:！!？?、（）()\[\]{}“”\"'’‘·—\-–…]+")

# 作者格式：姓 + 首字母（"Li M" / "Li, M." / "Li M.-L."）、中文姓名、机构名。
AUTHOR_INITIALS_RE = re.compile(
    r"^[A-Z][A-Za-z'’\-]+(?:[ ,]+[A-Z]\.?(?:[ \-]?[A-Z]\.?)*)$")
AUTHOR_COMMA_RE = re.compile(
    r"^[A-Z][A-Za-z'’\-]+,\s*[A-Z]\.(?:\s*[A-Z]\.)*$")
AUTHOR_CJK_RE = re.compile(r"^[\u4e00-\u9fff]{2,8}$")
AUTHOR_ORG_RE = re.compile(
    r"(?:Group|Consortium|Committee|Collaborat|Institute|University|"
    r"Association|Society|Team)$", re.IGNORECASE)
ET_AL_RE = re.compile(r"\bet\s+al\.?", re.IGNORECASE)

# 中文功能字：分词时先按这些字切断连续汉字段，再取二元组。
STOP_CHARS = frozenset(
    "的了和与及在是为我们也而或等中上下对从到其该这那可能会将并且因于之以"
    "被把让使得地着过个种些里外前后时若则即又很更最较略稍你我他她它它们您"
)

# 不作为内容词元的整词（自指词会让任意两句都"相似"）。
STOP_TOKENS = frozenset({
    "本文", "本研究", "我们", "作者", "该文", "文章", "一种", "一个",
    "the", "and", "for", "with", "that", "this", "from", "are", "was",
    "were", "has", "have", "been", "using", "based", "our", "their",
    "into", "than", "then", "also", "such", "can", "may", "more", "most",
    "not", "its", "it", "on", "in", "of", "to", "as", "by", "an", "be", "is",
})

# 方向词表：只判断"增益 / 削减"方向，不评价研究好坏。位于正文逻辑，属于
# 方法学词表（不是某篇文献或某个结论）。
DIRECTION_UP: tuple[str, ...] = (
    "提高", "提升", "增加", "上升", "增长", "扩大", "改善", "改进", "增强",
    "放大", "加剧", "延长", "改善", "increase", "improve", "higher", "gain",
)
DIRECTION_DOWN: tuple[str, ...] = (
    "降低", "下降", "减少", "缩短", "收窄", "减弱", "缩小", "缓解", "抑制",
    "削弱", "衰减", "decrease", "reduce", "lower", "decline", "drop",
)
DIRECTION_LEXICON: dict[str, int] = {
    **{word: 1 for word in DIRECTION_UP},
    **{word: -1 for word in DIRECTION_DOWN},
}
DIRECTION_WORDS = frozenset(DIRECTION_LEXICON)

# 否定词表：用于"极性分歧"提示，不直接判矛盾。
NEGATION_WORDS: tuple[str, ...] = (
    "并未", "并非", "没有", "未能", "无法", "不能", "不足以", "尚未", "不",
    "not", "cannot", "none", "never",
)
NEGATION_SET = frozenset(NEGATION_WORDS)

# 字段顺序检查：082 题录导出时记录的实际字段顺序写在 fields_order 里。
FIELD_ALIASES: dict[str, str] = {
    "author": "authors",
    "authors": "authors",
    "year": "year",
    "title": "title",
    "journal": "journal",
    "venue": "journal",
    "volume": "volume",
    "pages": "pages",
    "page": "pages",
    "doi": "doi",
}

DETAIL_FIELDS: tuple[str, ...] = (
    "citation_id", "key", "section", "resolved", "marker_present",
    "support_verdict", "score", "coverage", "weighted_coverage", "lcs_ratio",
    "anchor_count", "out_of_context", "polarity_divergence", "needs_revision",
    "sentence_sha256_12",
)

REVISION_FIELDS: tuple[str, ...] = (
    "revision_id", "target_type", "target_key", "issue_code", "severity",
    "field", "detail", "action", "evidence",
)

MD_EXISTENCE_BEGIN = "<!-- EXISTENCE:BEGIN -->"
MD_EXISTENCE_END = "<!-- EXISTENCE:END -->"
MD_SUPPORT_BEGIN = "<!-- SUPPORT:BEGIN -->"
MD_SUPPORT_END = "<!-- SUPPORT:END -->"


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序内部不变量被破坏"
# ---------------------------------------------------------------------------


class CitationSchemaError(ValueError):
    """输入引用数据不合规（缺 references/citations、条目类型错误）。"""


class ReferenceFieldError(ValueError):
    """单条题录字段类型错误（作者不是字符串列表、年份不是标量等）。"""


class PolicyError(ValueError):
    """策略参数不合法（阈值顺序颠倒、上下界矛盾、权重不为正）。"""


class SupportScoringError(RuntimeError):
    """支持度打分的内部不变量被破坏（分值为非有限数）。"""


class AuditBuildError(RuntimeError):
    """核查整包装配失败（题录数与逐条结论数不一致）。"""


class RenderError(RuntimeError):
    """产物渲染失败（机器复读标记缺失或结构不一致）。"""


# ---------------------------------------------------------------------------
# 2. 通用工具：类型收敛、归一化、哈希、编辑距离、子序列、分词
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _as_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(float(text))
        except (TypeError, ValueError):
            return default
    return default


def _as_float(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number):
            return number
        return default
    if isinstance(value, str):
        try:
            return float(value.strip())
        except (TypeError, ValueError):
            return default
    return default


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    return {}


def _as_sequence(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def normalize_space(text: Any) -> str:
    """折叠所有空白为单空格并去首尾空白；不改动标点与文字。"""
    return WHITESPACE_RE.sub(" ", _as_str(text)).strip()


def fold_width(text: Any) -> str:
    """全角转半角（NFKC），只用于比对与分词，不用于输出正文。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def normalize_for_match(text: Any) -> str:
    """比对用归一化：全角折半角、小写、去标点空白。"""
    folded = fold_width(text).lower()
    return PUNCT_RE.sub("", folded)


def sha256_text(text: Any) -> str:
    return io.sha256_bytes(_as_str(text).encode(io.ENCODING))


def sha256_obj(obj: Any) -> str:
    return io.sha256_bytes(io.dumps_json(obj, pretty=False).encode(io.ENCODING))


def levenshtein(left: str, right: str) -> int:
    """编辑距离（插入/删除/替换各计 1），标准两行动态规划。"""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ch_left in enumerate(left, 1):
        current = [i]
        for j, ch_right in enumerate(right, 1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (0 if ch_left == ch_right else 1)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def sequence_ratio(left: str, right: str) -> float:
    """归一化编辑相似度：1 - 距离/较长长度；空串对空串记 1.0。"""
    if not left and not right:
        return 1.0
    longest = max(len(left), len(right))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(left, right) / longest


def lcs_length(left: str, right: str) -> int:
    """最长公共子序列长度（字符级，两行动态规划）。"""
    if not left or not right:
        return 0
    if left == right:
        return len(left)
    previous = [0] * (len(right) + 1)
    for ch_left in left:
        current = [0]
        for j, ch_right in enumerate(right, 1):
            if ch_left == ch_right:
                current.append(previous[j - 1] + 1)
            else:
                current.append(max(previous[j], current[j - 1]))
        previous = current
    return previous[-1]


def lcs_ratio(left: str, right: str) -> float:
    """LCS 比率 = 2*LCS/(len_left+len_right)，对长度差异对称且有界。"""
    norm_left = normalize_for_match(left)
    norm_right = normalize_for_match(right)
    if not norm_left or not norm_right:
        return 0.0
    length = lcs_length(norm_left, norm_right)
    return round(2.0 * length / (len(norm_left) + len(norm_right)), 6)


def jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    set_left = {str(item) for item in left}
    set_right = {str(item) for item in right}
    if not set_left and not set_right:
        return 1.0
    if not set_left or not set_right:
        return 0.0
    union = len(set_left | set_right)
    return round(len(set_left & set_right) / union, 6) if union else 0.0


def containment(inner: Iterable[str], outer: Iterable[str]) -> float:
    """内集合有多少比例落在外集合里。"""
    set_inner = {str(item) for item in inner}
    set_outer = {str(item) for item in outer}
    if not set_inner or not set_outer:
        return 0.0
    return round(len(set_inner & set_outer) / len(set_inner), 6)


def _split_on_stop_chars(run: str) -> list[str]:
    segments: list[str] = []
    buffer: list[str] = []
    for ch in run:
        if ch in STOP_CHARS:
            if buffer:
                segments.append("".join(buffer))
                buffer = []
            continue
        buffer.append(ch)
    if buffer:
        segments.append("".join(buffer))
    return segments


def tokenize_content(text: Any) -> list[str]:
    """内容词元：拉丁词（去停用词）+ 中文二元组（按功能字切段后取 bi-gram）。"""
    folded = fold_width(text)
    tokens: list[str] = []
    for match in LATIN_WORD_RE.finditer(folded):
        word = match.group(0).lower()
        if len(word) >= 2 and word not in STOP_TOKENS:
            tokens.append(word)
    for run in CJK_RUN_RE.findall(folded):
        for segment in _split_on_stop_chars(run):
            if len(segment) == 1:
                if segment not in STOP_TOKENS:
                    tokens.append(segment)
                continue
            for index in range(len(segment) - 1):
                gram = segment[index:index + 2]
                if gram not in STOP_TOKENS:
                    tokens.append(gram)
    return tokens


def token_set(text: Any) -> set[str]:
    return set(tokenize_content(text))


def text_metrics(text: Any) -> dict[str, int]:
    """长度口径：有效长度 = 汉字数 + 拉丁词数 + 数字组数（不含标点空白）。"""
    raw = _as_str(text)
    cjk = len(CJK_CHAR_RE.findall(raw))
    latin_words = len(LATIN_WORD_RE.findall(raw))
    digit_groups = len(DIGIT_GROUP_RE.findall(raw))
    punctuation_runs = len(PUNCT_RE.findall(raw))
    return {
        "chars": len(raw),
        "cjk": cjk,
        "latin_words": latin_words,
        "digit_groups": digit_groups,
        "punctuation_runs": punctuation_runs,
        "effective_length": cjk + latin_words + digit_groups,
    }


def short_hash(text: Any, length: int = 12) -> str:
    return sha256_text(text)[: max(1, int(length))]


def unique_preserving_order(items: Iterable[str]) -> list[str]:
    """去重但保留首次出现顺序（用于引用键、问题代码等）。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = _as_str(item)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def is_finite_number(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return False


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def mean_or_zero(values: Sequence[float]) -> float:
    items = [float(item) for item in values]
    if not items:
        return 0.0
    return round(sum(items) / len(items), 6)


def min_or_none(values: Sequence[float]) -> float | None:
    items = [float(item) for item in values]
    return round(min(items), 6) if items else None


def max_or_none(values: Sequence[float]) -> float | None:
    items = [float(item) for item in values]
    return round(max(items), 6) if items else None


# ---------------------------------------------------------------------------
# 3. DOI：规范化、结构分解、格式诊断
# ---------------------------------------------------------------------------


def normalize_doi(raw: Any) -> str:
    """把各种书写形式收敛成裸 DOI：去 URL 前缀、尖括号、首尾空白，转小写。

    DOI 后缀大小写不敏感（ISO 26324），因此比对口径统一小写；
    输出正文仍用输入原值，避免改动作者的数据。
    """
    text = normalize_space(raw)
    if not text:
        return ""
    text = text.strip()
    while text.startswith("<") and text.endswith(">"):
        text = text[1:-1].strip()
    text = DOI_PREFIX_PATTERN.sub("", text)
    text = text.strip().rstrip(".,;")
    return text.lower()


def doi_diagnostics(raw: Any) -> dict[str, Any]:
    """DOI 结构诊断：返回规范化值、是否合法、问题代码与分解出的片段。

    这里检查的是**格式与结构**，不做任何网络解析，也不声称 DOI 已注册。
    """
    original = normalize_space(raw)
    normalized = normalize_doi(original)
    codes: list[str] = []
    if not original:
        return {
            "raw": "",
            "normalized": "",
            "present": False,
            "wellformed": False,
            "codes": ["doi_missing"],
            "registrant": "",
            "suffix": "",
            "suffix_length": 0,
            "matched_pattern": False,
        }
    if re.search(r"\s", original):
        codes.append("doi_whitespace")
    if not normalized.startswith("10."):
        codes.append("doi_malformed")
    prefix, separator, suffix = normalized.partition("/")
    registrant = prefix[3:] if prefix.startswith("10.") else ""
    registrant_ok = bool(registrant) and registrant.isdigit() \
        and 4 <= len(registrant) <= 9
    suffix_ok = bool(suffix.strip()) and not re.search(r"\s", suffix)
    if suffix and not suffix.isascii():
        suffix_ok = False
    pattern_ok = bool(DOI_PATTERN.match(normalized))
    if not separator or not registrant_ok or not suffix_ok or not pattern_ok:
        if "doi_malformed" not in codes:
            codes.append("doi_malformed")
    # 括号必须成对：DOI 后缀允许括号，但单边括号通常是抄录错误。
    if suffix.count("(") != suffix.count(")"):
        if "doi_malformed" not in codes:
            codes.append("doi_malformed")
    if suffix.startswith(".") or ".." in suffix:
        if "doi_malformed" not in codes:
            codes.append("doi_malformed")
    wellformed = not codes
    return {
        "raw": original,
        "normalized": normalized,
        "present": True,
        "wellformed": wellformed,
        "codes": codes,
        "registrant": registrant,
        "suffix": suffix,
        "suffix_length": len(suffix),
        "matched_pattern": pattern_ok,
    }


def validate_doi(raw: Any) -> bool:
    """DOI 是否通过本地格式校验（不代表真实存在）。"""
    return bool(doi_diagnostics(raw)["wellformed"])


# ---------------------------------------------------------------------------
# 4. 作者、年份、页码：解析与格式判定
# ---------------------------------------------------------------------------


AUTHOR_SEPARATORS = ("；", ";", "、", " and ", " & ")


def parse_authors(raw: Any) -> dict[str, Any]:
    """作者解析：接受列表或分隔字符串，返回作者列表与解析标记。

    列表是首选形态；字符串按中文分号/英文分号/顿号/"and" 切分。
    带 ``et al`` 时单独记录标记（题录需要补全作者，属格式问题）。
    """
    et_al = False
    if raw is None:
        return {"authors": [], "et_al": False, "source": "missing"}
    if isinstance(raw, (list, tuple)):
        items = [normalize_space(item) for item in raw]
        source = "list"
    elif isinstance(raw, str):
        text = normalize_space(raw)
        if not text:
            return {"authors": [], "et_al": False, "source": "empty"}
        if ET_AL_RE.search(text):
            et_al = True
            text = ET_AL_RE.sub(" ", text)
        for separator in AUTHOR_SEPARATORS:
            if separator in text:
                text = text.replace(separator, "|")
        items = [normalize_space(part) for part in text.split("|")]
        source = "string"
    else:
        raise ReferenceFieldError(
            f"authors 必须是字符串列表或字符串，收到 {type(raw).__name__}")
    cleaned: list[str] = []
    for item in items:
        text = normalize_space(item).strip(" ,，;；")
        if text:
            cleaned.append(text)
    for item in cleaned:
        if ET_AL_RE.search(item):
            et_al = True
    return {"authors": cleaned, "et_al": et_al, "source": source}


def author_style(author: str) -> str:
    """作者书写风格分类：initials / comma_initials / cjk / organization / unknown。

    只做形态分类，不校验真实姓名；分类为 unknown 时给格式提示。
    """
    text = normalize_space(author)
    if not text:
        return "unknown"
    if AUTHOR_CJK_RE.match(text):
        return "cjk"
    if AUTHOR_COMMA_RE.match(text):
        return "comma_initials"
    if AUTHOR_INITIALS_RE.match(text):
        return "initials"
    if AUTHOR_ORG_RE.search(text):
        return "organization"
    return "unknown"


def author_flags(authors: Sequence[str], et_al: bool) -> list[str]:
    """返回作者层面的格式问题代码列表。"""
    flags: list[str] = []
    if not authors:
        flags.append("authors_missing")
        return flags
    if et_al:
        flags.append("author_style")
    unknown = [item for item in authors if author_style(item) == "unknown"]
    if unknown and "author_style" not in flags:
        flags.append("author_style")
    return flags


def author_summary(authors: Sequence[str]) -> dict[str, Any]:
    """作者统计：人数、风格分布、首作者、是否全部可识别。"""
    styles = [author_style(item) for item in authors]
    counts: dict[str, int] = {}
    for style in styles:
        counts[style] = counts.get(style, 0) + 1
    return {
        "count": len(authors),
        "first": authors[0] if authors else "",
        "styles": counts,
        "unknown_count": counts.get("unknown", 0),
        "all_recognized": bool(authors) and counts.get("unknown", 0) == 0,
    }


def year_diagnostics(raw: Any, policy: "Policy") -> dict[str, Any]:
    """年份诊断：可解析性 + 区间合理性。

    年份常被写成 "2021."、"2021年"、"in press"；这里只接受能转成整数的写法，
    其余记为 year_type（作者需改），不猜年份。
    """
    codes: list[str] = []
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return {"value": None, "codes": ["year_missing"], "parsed": False}
    text = normalize_space(raw)
    parsed = False
    value: int | None = None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        candidate = int(raw)
        if float(raw) == candidate:
            value = candidate
            parsed = True
        else:
            codes.append("year_type")
    else:
        stripped = text.rstrip(".").strip()
        if stripped.endswith("年"):
            stripped = stripped[:-1].strip()
        if stripped.isdigit() and len(stripped) == 4:
            value = int(stripped)
            parsed = True
        else:
            codes.append("year_type")
    if isinstance(raw, str) and text and text != str(raw).strip():
        parsed = parsed or False
    if parsed and value is not None:
        if value > policy.year_max:
            codes.append("year_future")
        if value < policy.year_min:
            codes.append("year_below_range")
    return {"value": value, "codes": codes, "parsed": parsed}


def parse_pages(raw: Any) -> dict[str, Any]:
    """页码解析：支持 "101-118" / "101–118" / "e12345" / 单页 "77"。

    返回起止页与是否成段；顺序错误由调用方判为 page_order。
    """
    text = normalize_space(raw)
    if not text:
        return {"present": False, "low": None, "high": None,
                "span": None, "kind": "missing", "codes": []}
    match = PAGE_RANGE_RE.match(text)
    if match:
        low = int(match.group("low"))
        high = int(match.group("high"))
        return {
            "present": True,
            "low": low,
            "high": high,
            "span": high - low + 1 if high >= low else 0,
            "kind": "range",
            "codes": [] if high >= low else ["page_order"],
        }
    if PAGE_SINGLE_RE.match(text):
        value = int(text)
        return {"present": True, "low": value, "high": value, "span": 1,
                "kind": "single", "codes": []}
    if PAGE_ARTICLE_RE.match(text):
        return {"present": True, "low": None, "high": None, "span": None,
                "kind": "article_number", "codes": []}
    return {"present": True, "low": None, "high": None, "span": None,
            "kind": "malformed", "codes": ["page_format"]}


def normalize_field_name(raw: Any) -> str:
    text = normalize_space(raw).lower()
    return FIELD_ALIASES.get(text, text)


def check_field_order(observed: Sequence[Any]) -> dict[str, Any]:
    """题录字段顺序检查：把实际顺序与规范顺序比对，返回首个逆序位置。"""
    normalized = [normalize_field_name(item) for item in observed]
    filtered = [item for item in normalized if item in CANONICAL_FIELD_ORDER]
    if len(filtered) < 2:
        return {"checked": False, "ok": True, "observed": normalized,
                "violations": []}
    rank = {name: index for index, name in enumerate(CANONICAL_FIELD_ORDER)}
    violations: list[dict[str, Any]] = []
    highest = -1
    for position, name in enumerate(filtered):
        current = rank[name]
        if current < highest:
            violations.append({"position": position + 1, "field": name,
                               "expected_rank": current + 1})
        highest = max(highest, current)
    return {
        "checked": True,
        "ok": not violations,
        "observed": normalized,
        "canonical": list(CANONICAL_FIELD_ORDER),
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# 5. 方向与否定：断章取义检查的词法内核
# ---------------------------------------------------------------------------


def detect_direction(text: Any) -> dict[str, Any]:
    """净方向：增益词计数 - 削减词计数，取符号；计数相等时记 0（无结论）。"""
    body = fold_width(text).lower()
    up_hits: dict[str, int] = {}
    down_hits: dict[str, int] = {}
    for word in DIRECTION_UP:
        count = body.count(word)
        if count:
            up_hits[word] = count
    for word in DIRECTION_DOWN:
        count = body.count(word)
        if count:
            down_hits[word] = count
    up_total = sum(up_hits.values())
    down_total = sum(down_hits.values())
    if up_total == down_total:
        sign = 0
    elif up_total > down_total:
        sign = 1
    else:
        sign = -1
    return {
        "sign": sign,
        "up_total": up_total,
        "down_total": down_total,
        "up_hits": up_hits,
        "down_hits": down_hits,
        "net": up_total - down_total,
    }


def detect_negation(text: Any) -> dict[str, Any]:
    """否定词计数；返回命中的词与总数（用于极性分歧提示）。"""
    body = fold_width(text).lower()
    hits: dict[str, int] = {}
    for word in NEGATION_WORDS:
        count = body.count(word)
        if count:
            hits[word] = count
    return {"count": sum(hits.values()), "hits": hits}


def is_direction_token(token: str) -> bool:
    """判断一个词元是否属于方向词表（避免把方向词当成"内容锚点"）。"""
    if token in DIRECTION_WORDS:
        return True
    for word in DIRECTION_WORDS:
        if len(token) >= 2 and token in word:
            return True
    return False


def is_negation_token(token: str) -> bool:
    if token in NEGATION_SET:
        return True
    for word in NEGATION_WORDS:
        if len(token) >= 2 and token in word:
            return True
    return False


def anchor_tokens(claim: Any, evidence: Any) -> list[str]:
    """内容锚点：声称与证据共有的词元，去掉方向词与否定词后按字典序返回。"""
    shared = token_set(claim) & token_set(evidence)
    anchors = [token for token in shared
               if not is_direction_token(token)
               and not is_negation_token(token)]
    return sorted(anchors)


# ---------------------------------------------------------------------------
# 6. IDF 与支持度打分
# ---------------------------------------------------------------------------


def build_idf(evidence_token_sets: Sequence[Sequence[str]]) -> dict[str, Any]:
    """按本次题录集合现算 IDF：log((N+1)/(df+1)) + 1，平滑且恒为正。

    完全没出现在任何题录里的词元取 default_idf（df=0 时的上界），
    使"声称里出现了题录完全没提的词"被明显惩罚。
    """
    document_total = len([item for item in evidence_token_sets])
    document_frequency: dict[str, int] = {}
    for tokens in evidence_token_sets:
        for token in set(tokens):
            document_frequency[token] = document_frequency.get(token, 0) + 1
    table: dict[str, float] = {}
    for token, frequency in document_frequency.items():
        weight = math.log((document_total + 1.0) / (frequency + 1.0)) + 1.0
        table[token] = round(weight, 6)
    default = round(math.log(document_total + 1.0) + 1.0, 6)
    return {
        "document_total": document_total,
        "default_idf": default,
        "table": table,
        "vocabulary": len(table),
    }


def weighted_coverage(claim_tokens: Sequence[str],
                      evidence_tokens: Iterable[str],
                      idf: Mapping[str, Any]) -> dict[str, Any]:
    """IDF 加权覆盖率：命中词权重之和 / 声称词权重之和。"""
    evidence_set = {str(item) for item in evidence_tokens}
    table = _as_mapping(idf.get("table"))
    default = _as_float(idf.get("default_idf"), 1.0)
    unique = unique_preserving_order(claim_tokens)
    matched: list[str] = []
    total_weight = 0.0
    hit_weight = 0.0
    for token in unique:
        weight = _as_float(table.get(token), default)
        total_weight += weight
        if token in evidence_set:
            hit_weight += weight
            matched.append(token)
    ratio = (hit_weight / total_weight) if total_weight > 0 else 0.0
    return {
        "weighted_coverage": round(ratio, 6),
        "matched_tokens": sorted(matched),
        "unmatched_tokens": sorted(set(unique) - set(matched)),
        "total_weight": round(total_weight, 6),
        "hit_weight": round(hit_weight, 6),
    }


def score_support(claim: Any, evidence: Any, idf: Mapping[str, Any],
                  policy: "Policy") -> "SupportResult":
    """支持度打分：覆盖率、IDF 加权覆盖、LCS 比率加权，外加方向/极性判定。

    判定顺序：空输入 -> undetermined；方向相反且锚点足够 -> contradicts；
    否则按综合分落 supports / weak_support / unsupported；极性分歧只降级。
    """
    claim_text = normalize_space(claim)
    evidence_text = normalize_space(evidence)
    claim_tokens = tokenize_content(claim_text)
    evidence_tokens = tokenize_content(evidence_text)
    base = {
        "claim_chars": len(claim_text),
        "evidence_chars": len(evidence_text),
        "claim_token_count": len(set(claim_tokens)),
        "evidence_token_count": len(set(evidence_tokens)),
    }
    if not claim_tokens:
        return SupportResult(
            verdict=SUPPORT_UNDETERMINED, score=0.0, coverage=0.0,
            weighted_coverage=0.0, lcs_ratio=0.0, matched_tokens=[],
            anchors=[], direction_claim=0, direction_evidence=0,
            out_of_context=False, polarity_divergence=False,
            reason="声称文本为空或没有可比较的内容词元", detail=base)
    if not evidence_tokens:
        return SupportResult(
            verdict=SUPPORT_UNDETERMINED, score=0.0, coverage=0.0,
            weighted_coverage=0.0, lcs_ratio=0.0, matched_tokens=[],
            anchors=[], direction_claim=0, direction_evidence=0,
            out_of_context=False, polarity_divergence=False,
            reason="题录缺少标题与摘要等证据文本，无法比较", detail=base)
    evidence_set = set(evidence_tokens)
    claim_set = set(claim_tokens)
    coverage = len(claim_set & evidence_set) / len(claim_set)
    weighted = weighted_coverage(claim_tokens, evidence_tokens, idf)
    sequence = lcs_ratio(claim_text, evidence_text)
    score = (policy.weight_weighted * weighted["weighted_coverage"]
             + policy.weight_coverage * coverage
             + policy.weight_lcs * sequence)
    if not is_finite_number(score):
        raise SupportScoringError(f"支持度分值不是有限数：{score!r}")
    score = round(clamp(float(score), 0.0, 1.0), 6)
    anchors = anchor_tokens(claim_text, evidence_text)
    direction_claim = detect_direction(claim_text)
    direction_evidence = detect_direction(evidence_text)
    out_of_context = bool(
        direction_claim["sign"] and direction_evidence["sign"]
        and direction_claim["sign"] * direction_evidence["sign"] < 0
        and len(anchors) >= policy.anchor_overlap_min)
    negation_claim = detect_negation(claim_text)
    negation_evidence = detect_negation(evidence_text)
    polarity_divergence = bool(
        (negation_claim["count"] == 0) != (negation_evidence["count"] == 0)
        and len(anchors) >= policy.anchor_overlap_min)
    if out_of_context:
        verdict = SUPPORT_CONTRADICTS
        reason = ("声称与题录证据的方向相反，且共享内容锚点达到 "
                  f"{len(anchors)} 个")
    elif score >= policy.support_threshold:
        verdict = SUPPORT_SUPPORTS
        reason = (f"综合分 {score:.3f} 达到支持阈值 "
                  f"{policy.support_threshold:.3f}")
    elif score >= policy.weak_threshold:
        verdict = SUPPORT_WEAK
        reason = (f"综合分 {score:.3f} 落在弱支持区间 "
                  f"[{policy.weak_threshold:.3f}, "
                  f"{policy.support_threshold:.3f})")
    else:
        verdict = SUPPORT_UNSUPPORTED
        reason = (f"综合分 {score:.3f} 低于弱支持下限 "
                  f"{policy.weak_threshold:.3f}")
    if verdict == SUPPORT_SUPPORTS and polarity_divergence:
        verdict = SUPPORT_WEAK
        reason += "；但声称与证据的否定极性不一致，降级为弱支持"
    detail = dict(base)
    detail.update({
        "matched_token_sample": sorted(claim_set & evidence_set)[:12],
        "anchor_sample": anchors[:12],
        "evidence_containment": containment(evidence_tokens, claim_tokens),
        "negation_claim": negation_claim["count"],
        "negation_evidence": negation_evidence["count"],
        "direction_claim_net": direction_claim["net"],
        "direction_evidence_net": direction_evidence["net"],
    })
    return SupportResult(
        verdict=verdict,
        score=score,
        coverage=round(coverage, 6),
        weighted_coverage=weighted["weighted_coverage"],
        lcs_ratio=sequence,
        matched_tokens=sorted(claim_set & evidence_set),
        anchors=anchors,
        direction_claim=direction_claim["sign"],
        direction_evidence=direction_evidence["sign"],
        out_of_context=out_of_context,
        polarity_divergence=polarity_divergence,
        reason=reason,
        detail=detail,
    )


def aggregate_support(verdicts: Sequence[str]) -> str:
    """把一条题录下多条引用的支持度汇总：取最弱结论（保守口径）。

    次序（从强到弱）：supports > weak_support > undetermined >
    unsupported > contradicts。没有引用时返回 not_cited。
    """
    ranking = {
        SUPPORT_SUPPORTS: 4,
        SUPPORT_WEAK: 3,
        SUPPORT_UNDETERMINED: 2,
        SUPPORT_UNSUPPORTED: 1,
        SUPPORT_CONTRADICTS: 0,
    }
    items = [item for item in verdicts if item in ranking]
    if not items:
        return SUPPORT_NOT_CITED
    weakest = min(items, key=lambda item: ranking[item])
    return weakest


# ---------------------------------------------------------------------------
# 7. 数据模型：策略、题录、引用上下文、结论、问题、修订项、核查整包
# ---------------------------------------------------------------------------


@dataclass
class Policy:
    """核查策略：方法学参数，可被输入覆盖；不得出现自相矛盾的阈值。"""

    min_references: int = 1
    require_doi: bool = True
    require_journal: bool = True
    year_min: int = 1900
    year_max: int = 2100
    support_threshold: float = 0.62
    weak_threshold: float = 0.30
    anchor_overlap_min: int = 2
    weight_weighted: float = DEFAULT_WEIGHT_WEIGHTED
    weight_coverage: float = DEFAULT_WEIGHT_COVERAGE
    weight_lcs: float = DEFAULT_WEIGHT_LCS
    min_doi_valid_rate: float = 1.0
    min_existence_consistent_rate: float = 1.0
    min_support_classified_rate: float = 1.0
    max_unsupported_rate: float = 0.0
    max_out_of_context: int = 0
    max_dangling: int = 0
    max_uncited: int = 0
    max_error_issues: int = 0
    max_warning_issues: int = 12
    max_revision_items: int = 40

    def weight_sum(self) -> float:
        return round(float(self.weight_weighted) + float(self.weight_coverage)
                     + float(self.weight_lcs), 6)

    def validate(self) -> None:
        if self.min_references < 1:
            raise PolicyError("min_references 必须 >= 1")
        if self.year_min < 1000 or self.year_max > 2200:
            raise PolicyError("年份区间必须落在 [1000, 2200]")
        if self.year_min >= self.year_max:
            raise PolicyError(
                f"年份下界 {self.year_min} 不小于上界 {self.year_max}")
        if self.weak_threshold < 0.0 or self.support_threshold > 1.0:
            raise PolicyError("支持度阈值必须落在 [0,1]")
        if self.weak_threshold >= self.support_threshold:
            raise PolicyError(
                f"弱支持下限 {self.weak_threshold} 必须小于支持阈值 "
                f"{self.support_threshold}")
        if self.anchor_overlap_min < 1:
            raise PolicyError("anchor_overlap_min 必须 >= 1")
        weights = (self.weight_weighted, self.weight_coverage, self.weight_lcs)
        if any(not math.isfinite(float(item)) or float(item) <= 0.0
               for item in weights):
            raise PolicyError("打分权重必须为正的有限数")
        if abs(self.weight_sum() - 1.0) > 1e-6:
            raise PolicyError(f"打分权重之和应为 1，实际 {self.weight_sum()}")
        for name, value in (("min_doi_valid_rate", self.min_doi_valid_rate),
                            ("min_existence_consistent_rate",
                             self.min_existence_consistent_rate),
                            ("min_support_classified_rate",
                             self.min_support_classified_rate),
                            ("max_unsupported_rate",
                             self.max_unsupported_rate)):
            if not 0.0 <= float(value) <= 1.0:
                raise PolicyError(f"{name} 必须落在 [0,1]")
        for name, value in (("max_out_of_context", self.max_out_of_context),
                            ("max_dangling", self.max_dangling),
                            ("max_uncited", self.max_uncited),
                            ("max_error_issues", self.max_error_issues),
                            ("max_warning_issues", self.max_warning_issues),
                            ("max_revision_items", self.max_revision_items)):
            if int(value) < 0:
                raise PolicyError(f"{name} 不得为负")

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_references": int(self.min_references),
            "require_doi": bool(self.require_doi),
            "require_journal": bool(self.require_journal),
            "year_min": int(self.year_min),
            "year_max": int(self.year_max),
            "support_threshold": round(float(self.support_threshold), 6),
            "weak_threshold": round(float(self.weak_threshold), 6),
            "anchor_overlap_min": int(self.anchor_overlap_min),
            "weight_weighted": round(float(self.weight_weighted), 6),
            "weight_coverage": round(float(self.weight_coverage), 6),
            "weight_lcs": round(float(self.weight_lcs), 6),
            "weight_sum": self.weight_sum(),
            "min_doi_valid_rate": round(float(self.min_doi_valid_rate), 6),
            "min_existence_consistent_rate":
                round(float(self.min_existence_consistent_rate), 6),
            "min_support_classified_rate":
                round(float(self.min_support_classified_rate), 6),
            "max_unsupported_rate": round(float(self.max_unsupported_rate), 6),
            "max_out_of_context": int(self.max_out_of_context),
            "max_dangling": int(self.max_dangling),
            "max_uncited": int(self.max_uncited),
            "max_error_issues": int(self.max_error_issues),
            "max_warning_issues": int(self.max_warning_issues),
            "max_revision_items": int(self.max_revision_items),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "Policy":
        data = _as_mapping(payload)
        defaults = cls()
        policy = cls(
            min_references=_as_int(data.get("min_references"),
                                   defaults.min_references),
            require_doi=bool(data.get("require_doi", defaults.require_doi)),
            require_journal=bool(data.get("require_journal",
                                          defaults.require_journal)),
            year_min=_as_int(data.get("year_min"), defaults.year_min),
            year_max=_as_int(data.get("year_max"), defaults.year_max),
            support_threshold=_as_float(data.get("support_threshold"),
                                        defaults.support_threshold),
            weak_threshold=_as_float(data.get("weak_threshold"),
                                     defaults.weak_threshold),
            anchor_overlap_min=_as_int(data.get("anchor_overlap_min"),
                                       defaults.anchor_overlap_min),
            weight_weighted=_as_float(data.get("weight_weighted"),
                                      defaults.weight_weighted),
            weight_coverage=_as_float(data.get("weight_coverage"),
                                      defaults.weight_coverage),
            weight_lcs=_as_float(data.get("weight_lcs"),
                                 defaults.weight_lcs),
            min_doi_valid_rate=_as_float(data.get("min_doi_valid_rate"),
                                         defaults.min_doi_valid_rate),
            min_existence_consistent_rate=_as_float(
                data.get("min_existence_consistent_rate"),
                defaults.min_existence_consistent_rate),
            min_support_classified_rate=_as_float(
                data.get("min_support_classified_rate"),
                defaults.min_support_classified_rate),
            max_unsupported_rate=_as_float(data.get("max_unsupported_rate"),
                                           defaults.max_unsupported_rate),
            max_out_of_context=_as_int(data.get("max_out_of_context"),
                                       defaults.max_out_of_context),
            max_dangling=_as_int(data.get("max_dangling"),
                                 defaults.max_dangling),
            max_uncited=_as_int(data.get("max_uncited"),
                                defaults.max_uncited),
            max_error_issues=_as_int(data.get("max_error_issues"),
                                     defaults.max_error_issues),
            max_warning_issues=_as_int(data.get("max_warning_issues"),
                                       defaults.max_warning_issues),
            max_revision_items=_as_int(data.get("max_revision_items"),
                                       defaults.max_revision_items),
        )
        policy.validate()
        return policy


@dataclass
class ReferenceEntry:
    """一条参考文献题录：只保存输入给出的字段，不做任何补全。"""

    key: str
    authors: list[str]
    title: str
    year_raw: Any
    doi_raw: str
    journal: str = ""
    volume: str = ""
    pages: str = ""
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    ref_type: str = "journal"
    fields_order: list[str] = field(default_factory=list)
    index: int = 0

    def doi_normalized(self) -> str:
        return normalize_doi(self.doi_raw)

    def evidence_text(self) -> str:
        """证据文本 = 标题 + 关键词 + 摘要；全部来自输入，不补全。"""
        parts = [normalize_space(self.title)]
        if self.keywords:
            parts.append("；".join(normalize_space(item)
                                   for item in self.keywords))
        if self.abstract:
            parts.append(normalize_space(self.abstract))
        return "。".join(part for part in parts if part)

    def author_text(self) -> str:
        return "; ".join(self.authors)

    def sha256(self) -> str:
        return sha256_text(io.dumps_json(self.to_dict(), pretty=False))

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "index": int(self.index),
            "authors": list(self.authors),
            "title": self.title,
            "year_raw": self.year_raw,
            "doi_raw": self.doi_raw,
            "doi_normalized": self.doi_normalized(),
            "journal": self.journal,
            "volume": self.volume,
            "pages": self.pages,
            "abstract": self.abstract,
            "keywords": list(self.keywords),
            "ref_type": self.ref_type,
            "fields_order": list(self.fields_order),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceEntry":
        data = _as_mapping(payload)
        return cls(
            key=_as_str(data.get("key")),
            authors=[_as_str(item) for item in _as_sequence(
                data.get("authors"))],
            title=_as_str(data.get("title")),
            year_raw=data.get("year_raw"),
            doi_raw=_as_str(data.get("doi_raw")),
            journal=_as_str(data.get("journal")),
            volume=_as_str(data.get("volume")),
            pages=_as_str(data.get("pages")),
            abstract=_as_str(data.get("abstract")),
            keywords=[_as_str(item) for item in _as_sequence(
                data.get("keywords"))],
            ref_type=_as_str(data.get("ref_type")) or "journal",
            fields_order=[_as_str(item) for item in _as_sequence(
                data.get("fields_order"))],
            index=_as_int(data.get("index"), 0),
        )


@dataclass
class CitationContext:
    """一条正文引用：引用键 + 所在句 + 该句声称的内容。"""

    citation_id: str
    key: str
    sentence: str
    claim: str
    section: str = ""
    order: int = 0

    def marker_present(self) -> bool:
        """引用句中是否真的出现了引用键（大小写不敏感的子串判定）。"""
        needle = self.key.strip().lower()
        if not needle:
            return False
        return needle in self.sentence.lower()

    def sha256(self) -> str:
        return sha256_text(
            f"{self.key}\u0000{self.sentence}\u0000{self.claim}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "key": self.key,
            "sentence": self.sentence,
            "claim": self.claim,
            "section": self.section,
            "order": int(self.order),
            "marker_present": self.marker_present(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CitationContext":
        data = _as_mapping(payload)
        return cls(
            citation_id=_as_str(data.get("citation_id")),
            key=_as_str(data.get("key")),
            sentence=_as_str(data.get("sentence")),
            claim=_as_str(data.get("claim")),
            section=_as_str(data.get("section")),
            order=_as_int(data.get("order"), 0),
        )


@dataclass
class SupportResult:
    """一次支持度判定的完整结果：可复算的中间量 + 结论 + 理由。"""

    verdict: str
    score: float
    coverage: float
    weighted_coverage: float
    lcs_ratio: float
    matched_tokens: list[str]
    anchors: list[str]
    direction_claim: int
    direction_evidence: int
    out_of_context: bool
    polarity_divergence: bool
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)

    def label(self) -> str:
        return SUPPORT_LABELS.get(self.verdict, self.verdict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "label": self.label(),
            "score": round(float(self.score), 6),
            "coverage": round(float(self.coverage), 6),
            "weighted_coverage": round(float(self.weighted_coverage), 6),
            "lcs_ratio": round(float(self.lcs_ratio), 6),
            "matched_tokens": list(self.matched_tokens),
            "anchors": list(self.anchors),
            "direction_claim": int(self.direction_claim),
            "direction_evidence": int(self.direction_evidence),
            "out_of_context": bool(self.out_of_context),
            "polarity_divergence": bool(self.polarity_divergence),
            "reason": self.reason,
            "detail": dict(self.detail),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupportResult":
        data = _as_mapping(payload)
        verdict = _as_str(data.get("verdict"))
        if verdict not in SUPPORT_VERDICTS:
            raise SupportScoringError(f"未知支持度结论：{verdict!r}")
        return cls(
            verdict=verdict,
            score=_as_float(data.get("score"), 0.0),
            coverage=_as_float(data.get("coverage"), 0.0),
            weighted_coverage=_as_float(data.get("weighted_coverage"), 0.0),
            lcs_ratio=_as_float(data.get("lcs_ratio"), 0.0),
            matched_tokens=[_as_str(item) for item in _as_sequence(
                data.get("matched_tokens"))],
            anchors=[_as_str(item) for item in _as_sequence(
                data.get("anchors"))],
            direction_claim=_as_int(data.get("direction_claim"), 0),
            direction_evidence=_as_int(data.get("direction_evidence"), 0),
            out_of_context=bool(data.get("out_of_context")),
            polarity_divergence=bool(data.get("polarity_divergence")),
            reason=_as_str(data.get("reason")),
            detail=_as_mapping(data.get("detail")),
        )


@dataclass
class ExistenceResult:
    """一条题录的存在性结论（离线元数据口径）。"""

    verdict: str
    codes: list[str]
    doi_present: bool
    doi_wellformed: bool
    doi_normalized: str
    year_value: int | None
    statement: str
    network_checked: bool = False

    def label(self) -> str:
        return EXISTENCE_LABELS.get(self.verdict, self.verdict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "label": self.label(),
            "codes": list(self.codes),
            "doi_present": bool(self.doi_present),
            "doi_wellformed": bool(self.doi_wellformed),
            "doi_normalized": self.doi_normalized,
            "year_value": self.year_value,
            "statement": self.statement,
            "network_checked": bool(self.network_checked),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExistenceResult":
        data = _as_mapping(payload)
        verdict = _as_str(data.get("verdict"))
        if verdict not in EXISTENCE_VERDICTS:
            raise CitationSchemaError(f"未知存在性结论：{verdict!r}")
        year_raw = data.get("year_value")
        return cls(
            verdict=verdict,
            codes=[_as_str(item) for item in _as_sequence(data.get("codes"))],
            doi_present=bool(data.get("doi_present")),
            doi_wellformed=bool(data.get("doi_wellformed")),
            doi_normalized=_as_str(data.get("doi_normalized")),
            year_value=None if year_raw is None else _as_int(year_raw, 0),
            statement=_as_str(data.get("statement")),
            network_checked=bool(data.get("network_checked")),
        )


@dataclass
class FieldIssue:
    """一条字段/一致性问题：目标、代码、严重度、说明、建议动作。"""

    issue_id: str
    target_type: str
    target_key: str
    field_name: str
    code: str
    severity: str
    detail: str
    action: str
    evidence: str = ARTIFACT_REVISIONS

    def sort_key(self) -> tuple[int, str, str, str]:
        return (SEVERITY_ORDER.get(self.severity, 9), self.code,
                self.target_key, self.issue_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "target_type": self.target_type,
            "target_key": self.target_key,
            "field": self.field_name,
            "code": self.code,
            "severity": self.severity,
            "detail": self.detail,
            "action": self.action,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FieldIssue":
        data = _as_mapping(payload)
        severity = _as_str(data.get("severity"))
        return cls(
            issue_id=_as_str(data.get("issue_id")),
            target_type=_as_str(data.get("target_type")) or TARGET_REFERENCE,
            target_key=_as_str(data.get("target_key")),
            field_name=_as_str(data.get("field")),
            code=_as_str(data.get("code")),
            severity=severity if severity in SEVERITY_SET else SEVERITY_INFO,
            detail=_as_str(data.get("detail")),
            action=_as_str(data.get("action")),
            evidence=_as_str(data.get("evidence")) or ARTIFACT_REVISIONS,
        )


@dataclass
class RevisionItem:
    """修订清单的一项：由问题推导，含目标与建议动作。"""

    revision_id: str
    target_type: str
    target_key: str
    issue_code: str
    severity: str
    field_name: str
    detail: str
    action: str
    evidence: str = ARTIFACT_REVISIONS

    def sort_key(self) -> tuple[int, str, str, str]:
        return (SEVERITY_ORDER.get(self.severity, 9), self.issue_code,
                self.target_key, self.revision_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "target_type": self.target_type,
            "target_key": self.target_key,
            "issue_code": self.issue_code,
            "severity": self.severity,
            "field": self.field_name,
            "detail": self.detail,
            "action": self.action,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RevisionItem":
        data = _as_mapping(payload)
        severity = _as_str(data.get("severity"))
        return cls(
            revision_id=_as_str(data.get("revision_id")),
            target_type=_as_str(data.get("target_type")) or TARGET_REFERENCE,
            target_key=_as_str(data.get("target_key")),
            issue_code=_as_str(data.get("issue_code")),
            severity=severity if severity in SEVERITY_SET else SEVERITY_INFO,
            field_name=_as_str(data.get("field")),
            detail=_as_str(data.get("detail")),
            action=_as_str(data.get("action")),
            evidence=_as_str(data.get("evidence")) or ARTIFACT_REVISIONS,
        )


@dataclass
class ReferenceCheck:
    """一条题录的逐条结论：存在性 + 支持度汇总 + 问题清单 + 是否需修订。"""

    key: str
    index: int
    title: str
    doi: str
    doi_normalized: str
    year: int | None
    ref_type: str
    author_count: int
    cited_count: int
    existence: ExistenceResult
    support_verdict: str
    support_scores: list[float]
    best_score: float | None
    worst_score: float | None
    issue_codes: list[str]
    needs_revision: bool
    statement: str
    sha256_12: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "index": int(self.index),
            "title": self.title,
            "doi": self.doi,
            "doi_normalized": self.doi_normalized,
            "year": self.year,
            "ref_type": self.ref_type,
            "author_count": int(self.author_count),
            "cited_count": int(self.cited_count),
            "existence": self.existence.to_dict(),
            "support_verdict": self.support_verdict,
            "support_label": SUPPORT_LABELS.get(self.support_verdict,
                                                self.support_verdict),
            "support_scores": [round(float(item), 6)
                               for item in self.support_scores],
            "best_score": None if self.best_score is None
            else round(float(self.best_score), 6),
            "worst_score": None if self.worst_score is None
            else round(float(self.worst_score), 6),
            "issue_codes": list(self.issue_codes),
            "needs_revision": bool(self.needs_revision),
            "statement": self.statement,
            "sha256_12": self.sha256_12,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceCheck":
        data = _as_mapping(payload)
        best = data.get("best_score")
        worst = data.get("worst_score")
        return cls(
            key=_as_str(data.get("key")),
            index=_as_int(data.get("index"), 0),
            title=_as_str(data.get("title")),
            doi=_as_str(data.get("doi")),
            doi_normalized=_as_str(data.get("doi_normalized")),
            year=None if data.get("year") is None
            else _as_int(data.get("year"), 0),
            ref_type=_as_str(data.get("ref_type")),
            author_count=_as_int(data.get("author_count"), 0),
            cited_count=_as_int(data.get("cited_count"), 0),
            existence=ExistenceResult.from_dict(
                data.get("existence") or {}),
            support_verdict=_as_str(data.get("support_verdict")),
            support_scores=[_as_float(item, 0.0) for item in _as_sequence(
                data.get("support_scores"))],
            best_score=None if best is None else _as_float(best, 0.0),
            worst_score=None if worst is None else _as_float(worst, 0.0),
            issue_codes=[_as_str(item) for item in _as_sequence(
                data.get("issue_codes"))],
            needs_revision=bool(data.get("needs_revision")),
            statement=_as_str(data.get("statement")),
            sha256_12=_as_str(data.get("sha256_12")),
        )


@dataclass
class CitationCheck:
    """一条正文引用的结论：能否解析、是否标出引用键、支持度、是否需修订。"""

    citation_id: str
    key: str
    order: int
    section: str
    sentence: str
    claim: str
    resolved: bool
    marker_present: bool
    reference_index: int
    evidence_title: str
    evidence_abstract: str
    evidence_text: str
    support: SupportResult
    issue_codes: list[str]
    needs_revision: bool
    sentence_sha256_12: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "key": self.key,
            "order": int(self.order),
            "section": self.section,
            "sentence": self.sentence,
            "claim": self.claim,
            "resolved": bool(self.resolved),
            "marker_present": bool(self.marker_present),
            "reference_index": int(self.reference_index),
            "evidence_title": self.evidence_title,
            "evidence_abstract": self.evidence_abstract,
            "evidence_text": self.evidence_text,
            "support": self.support.to_dict(),
            "issue_codes": list(self.issue_codes),
            "needs_revision": bool(self.needs_revision),
            "existence_statement": self.existence_statement(),
            "statement": self.statement(),
            "sentence_sha256_12": self.sentence_sha256_12,
        }

    def existence_statement(self) -> str:
        """引用层面的存在性结论：有题录则指向逐条结论，无题录则明确缺失。"""
        if not self.resolved:
            return f"存在性：题录 {self.key} 缺失，无法核查"
        return (f"存在性：题录 {self.key} 见逐条结论"
                f"（题录序号 {self.reference_index}）")

    def statement(self) -> str:
        if not self.resolved:
            return (f"{self.existence_statement()}；支持度：无法判断"
                    "（需先补题录）")
        return (f"{self.existence_statement()}；支持度："
                f"{SUPPORT_LABELS.get(self.support.verdict, '')}"
                f"（综合分 {self.support.score:.3f}）")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CitationCheck":
        data = _as_mapping(payload)
        return cls(
            citation_id=_as_str(data.get("citation_id")),
            key=_as_str(data.get("key")),
            order=_as_int(data.get("order"), 0),
            section=_as_str(data.get("section")),
            sentence=_as_str(data.get("sentence")),
            claim=_as_str(data.get("claim")),
            resolved=bool(data.get("resolved")),
            marker_present=bool(data.get("marker_present")),
            reference_index=_as_int(data.get("reference_index"), 0),
            evidence_title=_as_str(data.get("evidence_title")),
            evidence_abstract=_as_str(data.get("evidence_abstract")),
            evidence_text=_as_str(data.get("evidence_text")),
            support=SupportResult.from_dict(data.get("support") or {}),
            issue_codes=[_as_str(item) for item in _as_sequence(
                data.get("issue_codes"))],
            needs_revision=bool(data.get("needs_revision")),
            sentence_sha256_12=_as_str(data.get("sentence_sha256_12")),
        )


@dataclass
class ParsedInput:
    """输入解析结果：题录 + 引用上下文 + 策略 + 稿件信息 + 声明字段。"""

    manuscript: dict[str, Any]
    references: list[ReferenceEntry]
    citations: list[CitationContext]
    policy: Policy
    synthetic: bool
    notice: str

    def reference_map(self) -> dict[str, ReferenceEntry]:
        return {entry.key: entry for entry in self.references}

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript": dict(self.manuscript),
            "references": [item.to_dict() for item in self.references],
            "citations": [item.to_dict() for item in self.citations],
            "policy": self.policy.to_dict(),
            "synthetic": bool(self.synthetic),
            "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ParsedInput":
        data = _as_mapping(payload)
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            references=[ReferenceEntry.from_dict(item) for item in
                        _as_sequence(data.get("references"))],
            citations=[CitationContext.from_dict(item) for item in
                       _as_sequence(data.get("citations"))],
            policy=Policy.from_dict(data.get("policy") or {}),
            synthetic=bool(data.get("synthetic")),
            notice=_as_str(data.get("notice")),
        )


@dataclass
class AuditBundle:
    """一次引用核查的完整结果：渲染与验收都以它为准。"""

    manuscript: dict[str, Any]
    policy: Policy
    idf: dict[str, Any]
    reference_checks: list[ReferenceCheck]
    citation_checks: list[CitationCheck]
    issues: list[FieldIssue]
    revisions: list[RevisionItem]
    stats: dict[str, Any]
    constraint_rows: list[dict[str, Any]]
    upstream: dict[str, Any]
    mode: str
    generated_at: str
    fingerprint: str
    fingerprint_payload: dict[str, Any]

    def reference_by_key(self, key: str) -> ReferenceCheck | None:
        for item in self.reference_checks:
            if item.key == key:
                return item
        return None

    def issues_by_severity(self, severity: str) -> list[FieldIssue]:
        return [item for item in self.issues if item.severity == severity]

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": STEP_NUM,
            "slug": SLUG,
            "mode": self.mode,
            "generated_at": self.generated_at,
            "scope": {
                "verification_scope": VERIFICATION_SCOPE,
                "network_checked": False,
                "network_statement": NETWORK_STATEMENT,
                "existence_semantics": (
                    "存在性结论只表示本地元数据自洽程度，"
                    "不表示已在现实世界核实文献存在"),
                "support_semantics": (
                    "支持度是声称与题录证据文本的规则化重合度判定，"
                    "属于筛查，不替代同行评议"),
            },
            "manuscript": dict(self.manuscript),
            "policy": self.policy.to_dict(),
            "idf": {
                "document_total": int(_as_int(self.idf.get("document_total"), 0)),
                "default_idf": round(_as_float(self.idf.get("default_idf"),
                                               0.0), 6),
                "vocabulary": int(_as_int(self.idf.get("vocabulary"), 0)),
                "table": {str(key): round(_as_float(value, 0.0), 6)
                          for key, value in
                          _as_mapping(self.idf.get("table")).items()},
            },
            "references": [item.to_dict() for item in self.reference_checks],
            "citations": [item.to_dict() for item in self.citation_checks],
            "issues": [item.to_dict() for item in self.issues],
            "revision_list": [item.to_dict() for item in self.revisions],
            "stats": dict(self.stats),
            "constraint_rows": [dict(row) for row in self.constraint_rows],
            "upstream": dict(self.upstream),
            "fingerprint": self.fingerprint,
            "fingerprint_payload": dict(self.fingerprint_payload),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuditBundle":
        data = _as_mapping(payload)
        return cls(
            manuscript=_as_mapping(data.get("manuscript")),
            policy=Policy.from_dict(data.get("policy") or {}),
            idf=_as_mapping(data.get("idf")),
            reference_checks=[ReferenceCheck.from_dict(item) for item in
                              _as_sequence(data.get("references"))],
            citation_checks=[CitationCheck.from_dict(item) for item in
                             _as_sequence(data.get("citations"))],
            issues=[FieldIssue.from_dict(item) for item in
                    _as_sequence(data.get("issues"))],
            revisions=[RevisionItem.from_dict(item) for item in
                       _as_sequence(data.get("revision_list"))],
            stats=_as_mapping(data.get("stats")),
            constraint_rows=[_as_mapping(item) for item in
                             _as_sequence(data.get("constraint_rows"))],
            upstream=_as_mapping(data.get("upstream")),
            mode=_as_str(data.get("mode")) or "selftest",
            generated_at=_as_str(data.get("generated_at")),
            fingerprint=_as_str(data.get("fingerprint")),
            fingerprint_payload=_as_mapping(data.get("fingerprint_payload")),
        )


# ---------------------------------------------------------------------------
# 8. 输入解析：schema 严格校验，缺字段/类型错误一律报错
# ---------------------------------------------------------------------------


def parse_policy(raw: Any) -> Policy:
    if raw is None:
        return Policy.from_dict({})
    if not isinstance(raw, Mapping):
        raise PolicyError(f"policy 必须是对象，收到 {type(raw).__name__}")
    return Policy.from_dict(dict(raw))


def _parse_string_list(raw: Any, *, where: str) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (str, bytes)):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise ReferenceFieldError(f"{where} 必须是字符串或字符串数组")
    cleaned: list[str] = []
    for index, item in enumerate(items, 1):
        if isinstance(item, (Mapping, list, tuple)):
            raise ReferenceFieldError(f"{where} 第 {index} 项必须是字符串")
        text = normalize_space(item)
        if text:
            cleaned.append(text)
    return cleaned


def parse_references(raw: Any) -> list[ReferenceEntry]:
    """题录解析：列表非空，每条必须有 key 与标题字段名（值可为空以报缺项）。

    key 缺失属于 schema 错误（无法建立引用映射），其余字段缺失留给字段检查
    产出可读的修订项，而不是直接拒绝整份输入。
    """
    if not isinstance(raw, (list, tuple)):
        raise CitationSchemaError(
            f"references 必须是数组，收到 {type(raw).__name__}")
    if not raw:
        raise CitationSchemaError("references 为空，无法做任何引用核查")
    entries: list[ReferenceEntry] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, Mapping):
            raise CitationSchemaError(f"references 第 {index} 项必须是对象")
        data = _as_mapping(item)
        key = normalize_space(data.get("key"))
        if not key:
            raise CitationSchemaError(f"references 第 {index} 项缺 key")
        authors_raw = data.get("authors")
        if authors_raw is None:
            parsed_authors = []
        elif isinstance(authors_raw, str):
            parsed_authors = parse_authors(authors_raw)["authors"]
        elif isinstance(authors_raw, (list, tuple)):
            parsed_authors = _parse_string_list(
                authors_raw, where=f"references[{index}].authors")
        else:
            raise ReferenceFieldError(
                f"references[{index}].authors 类型不支持："
                f"{type(authors_raw).__name__}")
        entries.append(ReferenceEntry(
            key=key,
            authors=parsed_authors,
            title=normalize_space(data.get("title")),
            year_raw=data.get("year"),
            doi_raw=_as_str(data.get("doi")),
            journal=normalize_space(data.get("journal")
                                    or data.get("venue")),
            volume=normalize_space(data.get("volume")),
            pages=normalize_space(data.get("pages")),
            abstract=normalize_space(data.get("abstract")),
            keywords=_parse_string_list(
                data.get("keywords"), where=f"references[{index}].keywords"),
            ref_type=normalize_space(data.get("type")
                                     or data.get("ref_type")) or "journal",
            fields_order=[_as_str(part) for part in _as_sequence(
                data.get("fields_order"))],
            index=_as_int(data.get("number"), index),
        ))
    return entries


def parse_citations(raw: Any) -> list[CitationContext]:
    """正文引用解析：每条必须有 key、所在句与声称内容（声称为空视为无依据）。"""
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise CitationSchemaError(
            f"citations 必须是数组，收到 {type(raw).__name__}")
    contexts: list[CitationContext] = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, Mapping):
            raise CitationSchemaError(f"citations 第 {index} 项必须是对象")
        data = _as_mapping(item)
        key = normalize_space(data.get("key"))
        if not key:
            raise CitationSchemaError(f"citations 第 {index} 项缺 key")
        sentence = normalize_space(data.get("sentence"))
        claim = normalize_space(data.get("claim"))
        if not claim:
            raise CitationSchemaError(
                f"citations 第 {index} 项（{key}）缺 claim（该句声称的内容）")
        citation_id = normalize_space(data.get("citation_id")) \
            or f"c{index:02d}"
        contexts.append(CitationContext(
            citation_id=citation_id,
            key=key,
            sentence=sentence or claim,
            claim=claim,
            section=normalize_space(data.get("section")),
            order=_as_int(data.get("order"), index),
        ))
    return contexts


def parse_input(payload: Any) -> ParsedInput:
    """把输入 JSON 解析成题录 + 引用 + 策略；结构不合规时抛领域异常。"""
    if not isinstance(payload, Mapping):
        raise CitationSchemaError("输入必须是 JSON 对象")
    data = _as_mapping(payload)
    manuscript_raw = _as_mapping(data.get("manuscript"))
    manuscript = {
        "title": normalize_space(manuscript_raw.get("title")),
        "venue": normalize_space(manuscript_raw.get("venue")),
        "language": normalize_space(manuscript_raw.get("language")) or "zh",
        "version": normalize_space(manuscript_raw.get("version")),
    }
    references = parse_references(data.get("references"))
    citations = parse_citations(data.get("citations"))
    policy = parse_policy(data.get("policy"))
    if len(references) < policy.min_references:
        raise CitationSchemaError(
            f"题录 {len(references)} 条，低于策略下限 {policy.min_references}")
    seen: set[str] = set()
    duplicates: list[str] = []
    for entry in references:
        if entry.key in seen:
            duplicates.append(entry.key)
        seen.add(entry.key)
    if duplicates:
        raise CitationSchemaError(
            f"题录 key 重复：{sorted(set(duplicates))}（引用映射无法唯一确定）")
    return ParsedInput(
        manuscript=manuscript,
        references=references,
        citations=citations,
        policy=policy,
        synthetic=bool(data.get("synthetic")),
        notice=normalize_space(data.get("notice")),
    )


def detect_duplicate_dois(references: Sequence[ReferenceEntry]) -> dict[str, list[str]]:
    """同一规范化 DOI 被多条题录使用：DOI -> 引用键列表（只保留重复项）。"""
    bucket: dict[str, list[str]] = {}
    for entry in references:
        doi = entry.doi_normalized()
        if not doi:
            continue
        bucket.setdefault(doi, []).append(entry.key)
    return {doi: keys for doi, keys in bucket.items() if len(keys) > 1}


def detect_duplicate_citations(citations: Sequence[CitationContext]) -> list[str]:
    """同键同句重复引用：返回重复的 citation_id 列表。"""
    seen: dict[tuple[str, str], str] = {}
    duplicates: list[str] = []
    for item in citations:
        signature = (item.key.lower(),
                     normalize_for_match(item.sentence))
        if signature in seen:
            duplicates.append(item.citation_id)
        else:
            seen[signature] = item.citation_id
    return duplicates


def first_appearance_ranks(citations: Sequence[CitationContext]) -> dict[str, int]:
    """每个引用键在正文中首次出现的次序（1 开始），用于编号一致性检查。"""
    ranks: dict[str, int] = {}
    next_rank = 1
    for item in citations:
        if item.key not in ranks:
            ranks[item.key] = next_rank
            next_rank += 1
    return ranks


# ---------------------------------------------------------------------------
# 9. 字段问题采集：题录层面逐项判定，问题驱动存在性结论与修订清单
# ---------------------------------------------------------------------------

KNOWN_REF_TYPES = frozenset({
    "journal", "conference", "book", "chapter", "preprint", "report",
    "thesis", "dataset", "web", "standard",
})

# 问题代码 -> (严重度, 建议动作)。严重度可按策略调整（DOI 必填与否）。
ISSUE_TEMPLATES: dict[str, tuple[str, str]] = {
    "key_missing": (SEVERITY_ERROR, "为该条题录分配唯一的引用键"),
    "key_malformed": (SEVERITY_ERROR,
                      "引用键改为字母开头、只含字母数字与 _ . : - 的形式"),
    "key_duplicate": (SEVERITY_ERROR, "为重复的引用键改用唯一键名"),
    "doi_missing": (SEVERITY_ERROR, "补 DOI，或按策略显式声明该文献无 DOI"),
    "doi_malformed": (SEVERITY_ERROR,
                      "按 10.<4-9 位注册码>/<后缀> 形式重抄 DOI"),
    "doi_whitespace": (SEVERITY_ERROR, "删除 DOI 中的空白字符"),
    "doi_duplicate": (SEVERITY_ERROR, "两条题录指向同一 DOI，确认后合并或改正"),
    "authors_missing": (SEVERITY_ERROR, "补全作者名单（姓 + 名首字母或中文姓名）"),
    "author_style": (SEVERITY_WARNING,
                     "把作者统一为“姓 + 首字母”或完整中文姓名，去掉 et al"),
    "title_missing": (SEVERITY_ERROR, "补全文献标题"),
    "title_style": (SEVERITY_WARNING, "去掉标题末尾句点，并核对大小写"),
    "year_missing": (SEVERITY_ERROR, "补出版年份"),
    "year_type": (SEVERITY_WARNING, "年份写成四位整数"),
    "year_future": (SEVERITY_ERROR, "核对年份是否超出可接受上限"),
    "year_below_range": (SEVERITY_ERROR, "核对年份是否早于可接受下限"),
    "journal_missing": (SEVERITY_ERROR, "补期刊/会议名称"),
    "volume_missing": (SEVERITY_INFO, "补卷号（若该刊有卷号）"),
    "pages_missing": (SEVERITY_INFO, "补页码或文章号"),
    "page_format": (SEVERITY_WARNING, "页码改为“起页-止页”或文章号形式"),
    "page_order": (SEVERITY_ERROR, "起页大于止页，核对页码范围"),
    "ref_type_unknown": (SEVERITY_WARNING,
                         "文献类型改为 journal/conference/book/preprint 等"),
    "field_order_mismatch": (SEVERITY_WARNING,
                             "按“作者-年份-标题-期刊-卷-页码-DOI”的顺序重排字段"),
    "citation_dangling": (SEVERITY_ERROR,
                          "正文引用的键在题录中不存在：补题录或删除该引用"),
    "citation_marker_absent": (SEVERITY_ERROR,
                               "引用句未出现该引用键：补标记或改用正确的键"),
    "citation_duplicate": (SEVERITY_WARNING, "同一句重复引用同一文献，合并为一处"),
    "citation_unsupported": (SEVERITY_ERROR,
                             "题录证据不支持该句声称：改写句子或换用合适文献"),
    "citation_weak": (SEVERITY_WARNING,
                      "支持度偏弱：核对原文表述，必要时补更直接的文献"),
    "citation_out_of_context": (SEVERITY_ERROR,
                                "声称与文献方向相反：核对原文，改写或撤换引用"),
    "citation_undetermined": (SEVERITY_WARNING,
                              "缺证据文本或题录：补摘要/题录后再判支持度"),
    "citation_polarity": (SEVERITY_WARNING,
                          "声称与文献的否定极性不一致：核对原文是否含否定"),
    "citation_order_mismatch": (SEVERITY_WARNING,
                                "首次引用次序与题录编号不一致：按出现顺序重排编号"),
    "reference_uncited": (SEVERITY_ERROR,
                          "题录未被正文引用：删除或在正文相应位置引用"),
    "upstream_reference_missing": (SEVERITY_WARNING,
                                   "该键未出现在 082 参考文献表中：核对两处题录"),
    "upstream_doi_mismatch": (SEVERITY_ERROR,
                              "该键的 DOI 与 082 题录不一致：确认哪一处正确"),
    "upstream_unavailable": (SEVERITY_INFO,
                             "082 参考文献不可用：本步不做上游对照"),
    "no_network_verification": (SEVERITY_INFO,
                                "若需外部确认文献存在，须在联网环境另行核验"),
}


def _issue(issue_id: str, target_type: str, target_key: str, field_name: str,
           code: str, detail: str,
           evidence: str = ARTIFACT_REVISIONS) -> FieldIssue:
    template = ISSUE_TEMPLATES.get(code, (SEVERITY_WARNING, "按报告说明修正"))
    return FieldIssue(
        issue_id=issue_id,
        target_type=target_type,
        target_key=target_key,
        field_name=field_name,
        code=code,
        severity=template[0],
        detail=detail,
        action=template[1],
        evidence=evidence,
    )


def collect_reference_issues(entry: ReferenceEntry, policy: Policy,
                             duplicate_keys: set[str],
                             duplicate_dois: Mapping[str, list[str]],
                             cited_count: int,
                             idf_has_evidence: bool = True,
                             ) -> list[FieldIssue]:
    """采集一条题录的全部字段问题（顺序稳定，便于逐行复核）。"""
    issues: list[FieldIssue] = []
    prefix = f"R{entry.index:02d}"
    counter = [0]

    def add(field_name: str, code: str, detail: str) -> None:
        counter[0] += 1
        issues.append(_issue(f"{prefix}-{counter[0]:02d}", TARGET_REFERENCE,
                             entry.key, field_name, code, detail))

    if not entry.key:
        add("key", "key_missing", "题录没有引用键")
    elif not KEY_PATTERN.match(entry.key):
        add("key", "key_malformed",
            f"引用键 {entry.key!r} 不符合字母开头、仅含字母数字与 _.:- 的约定")
    if entry.key in duplicate_keys:
        add("key", "key_duplicate", f"引用键 {entry.key!r} 在题录中重复出现")

    diagnostics = doi_diagnostics(entry.doi_raw)
    if not diagnostics["present"]:
        if policy.require_doi:
            add("doi", "doi_missing", "该题录没有 DOI，策略要求补齐")
        else:
            add("doi", "doi_missing", "该题录没有 DOI（策略允许，仅记录）")
    else:
        for code in diagnostics["codes"]:
            detail = {
                "doi_whitespace": f"DOI 原值 {entry.doi_raw!r} 含空白字符",
                "doi_malformed": (
                    f"DOI {entry.doi_raw!r} 未通过 10.<注册码>/<后缀> 结构检查"
                    f"（注册码 {diagnostics['registrant'] or '缺失'}，"
                    f"后缀长度 {diagnostics['suffix_length']}）"),
            }.get(code, f"DOI {entry.doi_raw!r} 存在问题 {code}")
            add("doi", code, detail)
        duplicated = duplicate_dois.get(diagnostics["normalized"]) or []
        if len(duplicated) > 1:
            add("doi", "doi_duplicate",
                f"规范化 DOI {diagnostics['normalized']} 被 "
                f"{sorted(duplicated)} 共用")

    author_flags_found = author_flags(entry.authors, bool(
        ET_AL_RE.search(entry.author_text())))
    if "authors_missing" in author_flags_found:
        add("authors", "authors_missing", "题录没有作者")
    if "author_style" in author_flags_found:
        unknown = [item for item in entry.authors
                   if author_style(item) == "unknown"]
        add("authors", "author_style",
            f"作者书写需规范：{unknown[:4] or entry.authors[:4]}")

    if not entry.title:
        add("title", "title_missing", "题录没有标题")
    else:
        title_flags: list[str] = []
        if entry.title.endswith("."):
            title_flags.append("标题以句点结尾")
        if entry.title.isupper() and len(entry.title) > 8:
            title_flags.append("标题全大写")
        if title_flags:
            add("title", "title_style", "；".join(title_flags))

    year_state = year_diagnostics(entry.year_raw, policy)
    for code in year_state["codes"]:
        detail = {
            "year_missing": "题录没有年份",
            "year_type": f"年份 {entry.year_raw!r} 不是四位整数",
            "year_future": f"年份 {year_state['value']} 超出上限 "
                           f"{policy.year_max}",
            "year_below_range": f"年份 {year_state['value']} 早于下限 "
                                f"{policy.year_min}",
        }.get(code, f"年份问题 {code}")
        add("year", code, detail)

    if not entry.journal:
        if policy.require_journal and entry.ref_type == "journal":
            add("journal", "journal_missing", "期刊类题录缺期刊名")
        else:
            add("journal", "journal_missing", "题录缺期刊/会议名（仅记录）")

    if not entry.volume:
        add("volume", "volume_missing", "题录没有卷号")
    if not entry.pages:
        add("pages", "pages_missing", "题录没有页码或文章号")
    else:
        pages = parse_pages(entry.pages)
        for code in pages["codes"]:
            detail = {
                "page_format": f"页码 {entry.pages!r} 无法按页码规则解析",
                "page_order": (f"页码 {pages['low']}-{pages['high']} "
                               "起页大于止页"),
            }.get(code, f"页码问题 {code}")
            add("pages", code, detail)

    if entry.ref_type and entry.ref_type.lower() not in KNOWN_REF_TYPES:
        add("type", "ref_type_unknown",
            f"文献类型 {entry.ref_type!r} 不在受控清单内")

    if entry.fields_order:
        order = check_field_order(entry.fields_order)
        if order["checked"] and not order["ok"]:
            first = order["violations"][0]
            add("fields_order", "field_order_mismatch",
                f"字段顺序在 {first['field']} 处出现逆序"
                f"（实际顺序 {order['observed']}）")

    if cited_count == 0 and entry.key:
        add("key", "reference_uncited", "该题录没有被正文引用")
    return issues


def verdict_from_codes(codes: Iterable[str]) -> str:
    """存在性结论的判定函数：只看问题代码集合，按严重级优先取一类。

    该函数同时被核查构建与验收复算调用，保证"结论"可由产物里的代码重算。
    """
    code_set = {_as_str(item) for item in codes}
    if {"key_duplicate", "doi_duplicate"} & code_set:
        return EXIST_RECORD_CONFLICT
    if {"doi_malformed", "doi_whitespace"} & code_set:
        return EXIST_IDENTIFIER_MALFORMED
    if "doi_missing" in code_set:
        return EXIST_IDENTIFIER_ABSENT
    if {"key_missing", "key_malformed", "authors_missing", "title_missing",
        "journal_missing", "year_missing"} & code_set:
        return EXIST_INCOMPLETE
    if {"year_future", "year_below_range", "year_type"} & code_set:
        return EXIST_YEAR_IMPLAUSIBLE
    return EXIST_LOCAL_CONSISTENT


def existence_from_issues(entry: ReferenceEntry, policy: Policy,
                          issues: Sequence[FieldIssue]) -> ExistenceResult:
    """由字段问题推导存在性结论：取最严重的一类，附可复算的说明。"""
    codes = [item.code for item in issues]
    code_set = set(codes)
    diagnostics = doi_diagnostics(entry.doi_raw)
    year_state = year_diagnostics(entry.year_raw, policy)
    verdict = verdict_from_codes(codes)
    if verdict == EXIST_LOCAL_CONSISTENT:
        statement = ("本地元数据自洽：DOI 格式、必填字段、年份区间均通过；"
                     "未联网核验，故不声明该文献已在现实世界存在")
    elif verdict == EXIST_IDENTIFIER_MALFORMED:
        statement = ("DOI 结构不符合 10.<注册码>/<后缀> 约定，"
                     "无法据此检索；须改正后重新核查")
    elif verdict == EXIST_IDENTIFIER_ABSENT:
        statement = "缺可解析标识符（DOI），只能按题名人工核对"
    elif verdict == EXIST_RECORD_CONFLICT:
        statement = "题录存在重复键或重复 DOI，记录不唯一，须先消歧"
    elif verdict == EXIST_YEAR_IMPLAUSIBLE:
        statement = "年份不可解析或超出可接受区间，题录时序不可信"
    else:
        statement = "必填字段不完整（作者/标题/年份/期刊），无法做完整性核查"
    return ExistenceResult(
        verdict=verdict,
        codes=sorted(code_set),
        doi_present=bool(diagnostics["present"]),
        doi_wellformed=bool(diagnostics["wellformed"]),
        doi_normalized=diagnostics["normalized"],
        year_value=year_state["value"],
        statement=statement,
        network_checked=False,
    )


# ---------------------------------------------------------------------------
# 10. 引用层面：解析、支持度、标记、重复、编号
# ---------------------------------------------------------------------------


def citation_issue_codes(check: CitationCheck,
                         duplicate: bool) -> list[str]:
    """由一条引用的判定结果生成问题代码列表（顺序固定）。"""
    codes: list[str] = []
    if not check.resolved:
        codes.append("citation_dangling")
    if not check.marker_present:
        codes.append("citation_marker_absent")
    if duplicate:
        codes.append("citation_duplicate")
    if check.support.verdict == SUPPORT_CONTRADICTS:
        codes.append("citation_out_of_context")
    elif check.support.verdict == SUPPORT_UNSUPPORTED:
        codes.append("citation_unsupported")
    elif check.support.verdict == SUPPORT_WEAK:
        codes.append("citation_weak")
    elif check.support.verdict == SUPPORT_UNDETERMINED:
        codes.append("citation_undetermined")
    if check.support.polarity_divergence:
        codes.append("citation_polarity")
    return codes


def build_citation_check(context: CitationContext,
                         references: Mapping[str, ReferenceEntry],
                         idf: Mapping[str, Any], policy: Policy,
                         duplicate: bool = False) -> CitationCheck:
    """对一条正文引用做完整判定；题录缺失时支持度记 undetermined。"""
    entry = references.get(context.key)
    resolved = entry is not None
    marker_present = context.marker_present()
    if resolved:
        evidence_title = entry.title
        evidence_abstract = entry.abstract
        evidence = entry.evidence_text()
        support = score_support(context.claim, evidence, idf, policy)
        reference_index = entry.index
    else:
        evidence_title = ""
        evidence_abstract = ""
        evidence = ""
        support = SupportResult(
            verdict=SUPPORT_UNDETERMINED, score=0.0, coverage=0.0,
            weighted_coverage=0.0, lcs_ratio=0.0, matched_tokens=[],
            anchors=[], direction_claim=0, direction_evidence=0,
            out_of_context=False, polarity_divergence=False,
            reason=f"引用键 {context.key} 在题录中不存在，无法比较",
            detail={"resolved": False})
        reference_index = 0
    provisional = CitationCheck(
        citation_id=context.citation_id,
        key=context.key,
        order=context.order,
        section=context.section,
        sentence=context.sentence,
        claim=context.claim,
        resolved=resolved,
        marker_present=marker_present,
        reference_index=reference_index,
        evidence_title=evidence_title,
        evidence_abstract=evidence_abstract,
        evidence_text=evidence,
        support=support,
        issue_codes=[],
        needs_revision=False,
        sentence_sha256_12=short_hash(context.sentence),
    )
    codes = citation_issue_codes(provisional, duplicate)
    provisional.issue_codes = codes
    provisional.needs_revision = bool(codes)
    return provisional


def reference_issue_codes(issues: Sequence[FieldIssue]) -> list[str]:
    return unique_preserving_order(item.code for item in issues)


def build_reference_check(entry: ReferenceEntry, policy: Policy,
                          duplicate_keys: set[str],
                          duplicate_dois: Mapping[str, list[str]],
                          citations: Sequence[CitationCheck],
                          ) -> tuple[ReferenceCheck, list[FieldIssue]]:
    """汇总一条题录：字段问题 + 存在性 + 支持度（取最弱）+ 是否需修订。

    返回 ``(结论, 问题清单)``，避免同一批字段问题被两次采集造成 ID 冲突。
    """
    own = [item for item in citations if item.key == entry.key]
    scores = [item.support.score for item in own
              if item.support.verdict != SUPPORT_UNDETERMINED]
    aggregate = aggregate_support([item.support.verdict for item in own])
    issues = collect_reference_issues(
        entry, policy, duplicate_keys, duplicate_dois, len(own))
    existence = existence_from_issues(entry, policy, issues)
    codes = reference_issue_codes(issues)
    needs_revision = bool(
        any(item.severity == SEVERITY_ERROR for item in issues)
        or any(item.needs_revision for item in own)
        or any(item.code in ("author_style", "title_style", "year_type",
                             "page_format", "field_order_mismatch")
               for item in issues))
    statement = (f"存在性：{existence.label()}；支持度："
                 f"{SUPPORT_LABELS.get(aggregate, aggregate)}"
                 f"（{len(own)} 处引用）")
    check = ReferenceCheck(
        key=entry.key,
        index=entry.index,
        title=entry.title,
        doi=entry.doi_raw,
        doi_normalized=entry.doi_normalized(),
        year=existence.year_value,
        ref_type=entry.ref_type,
        author_count=len(entry.authors),
        cited_count=len(own),
        existence=existence,
        support_verdict=aggregate,
        support_scores=scores,
        best_score=max_or_none(scores),
        worst_score=min_or_none(scores),
        issue_codes=codes,
        needs_revision=needs_revision,
        statement=statement,
        sha256_12=short_hash(entry.key + "\u0000" + entry.title
                             + "\u0000" + entry.doi_normalized()),
    )
    return check, issues


def citation_order_issues(references: Sequence[ReferenceEntry],
                          ranks: Mapping[str, int]) -> list[FieldIssue]:
    """首次出现次序与题录编号不一致：按题录逐条给提示。"""
    issues: list[FieldIssue] = []
    for entry in references:
        rank = ranks.get(entry.key)
        if rank is None:
            continue
        if entry.index and rank != entry.index:
            issues.append(_issue(
                f"O{entry.index:02d}-order", TARGET_REFERENCE, entry.key,
                "key", "citation_order_mismatch",
                f"首次出现在正文第 {rank} 位，但题录编号为 {entry.index}"))
    return issues


# ---------------------------------------------------------------------------
# 11. 上游 082 参考文献（可选）：只读对照，缺失如实记录
# ---------------------------------------------------------------------------


def _relative_to_root(path: _Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def read_upstream(ctx: Any) -> dict[str, Any]:
    """读取 082 的参考文献 CSV；不可用只记录原因，绝不编造对照结果。"""
    state: dict[str, Any] = {
        "available": False,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "",
        "path": "",
        "rows": 0,
        "keys": [],
        "dois": {},
        "sha256": "",
        "reason": "",
    }
    view = ctx.upstream(UPSTREAM_STEP, optional=True)
    if view is None:
        state["reason"] = "082 主产物不存在（可选上游，按不可用记录）"
        return state
    state["main_artifact"] = _relative_to_root(_Path(view.path))
    base = _Path(view.path)
    directory = base if base.is_dir() else base.parent
    candidate = directory / UPSTREAM_REFERENCES_FILE
    if not candidate.is_file():
        state["reason"] = f"082 目录内没有 {UPSTREAM_REFERENCES_FILE}"
        return state
    try:
        rows = io.read_csv(candidate)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        state["reason"] = f"082 参考文献 CSV 读取失败：{exc}"
        return state
    keys: list[str] = []
    dois: dict[str, str] = {}
    for row in rows:
        key = normalize_space(row.get("key"))
        if not key:
            continue
        keys.append(key)
        dois[key] = normalize_doi(row.get("doi"))
    state.update({
        "available": bool(keys),
        "path": _relative_to_root(candidate),
        "rows": len(rows),
        "keys": keys,
        "dois": dois,
        "sha256": io.sha256_file(candidate),
        "reason": "已读取 082 参考文献表用于键与 DOI 对照" if keys
                  else "082 参考文献表为空",
    })
    return state


def compare_upstream(state: Mapping[str, Any],
                     references: Sequence[ReferenceEntry],
                     ) -> dict[str, Any]:
    """本步题录与 082 参考文献表对照：键缺失与 DOI 不一致分别统计。"""
    result: dict[str, Any] = {
        "available": bool(state.get("available")),
        "matched_keys": [],
        "missing_in_upstream": [],
        "extra_in_upstream": [],
        "doi_mismatch": [],
        "reference_total": len(references),
        "upstream_total": len(_as_sequence(state.get("keys"))),
    }
    if not state.get("available"):
        return result
    upstream_keys = [_as_str(item) for item in _as_sequence(state.get("keys"))]
    upstream_set = set(upstream_keys)
    upstream_dois = _as_mapping(state.get("dois"))
    ours = {entry.key for entry in references}
    result["missing_in_upstream"] = sorted(ours - upstream_set)
    result["extra_in_upstream"] = sorted(upstream_set - ours)
    for entry in references:
        if entry.key not in upstream_set:
            continue
        result["matched_keys"].append(entry.key)
        theirs = _as_str(upstream_dois.get(entry.key))
        mine = entry.doi_normalized()
        if theirs and mine and theirs != mine:
            result["doi_mismatch"].append({
                "key": entry.key, "ours": mine, "upstream": theirs})
    return result


def upstream_issues(state: Mapping[str, Any],
                    comparison: Mapping[str, Any]) -> list[FieldIssue]:
    """把上游对照结果转成问题项；不可用记一条 info，不当作失败。"""
    issues: list[FieldIssue] = []
    if not state.get("available"):
        issues.append(_issue(
            "U01-unavailable", TARGET_GLOBAL, f"step:{UPSTREAM_STEP:03d}",
            "upstream", "upstream_unavailable",
            _as_str(state.get("reason")) or "082 参考文献不可用"))
        return issues
    missing = [_as_str(item) for item in
               _as_sequence(comparison.get("missing_in_upstream"))]
    if missing:
        issues.append(_issue(
            "U02-missing", TARGET_GLOBAL, f"step:{UPSTREAM_STEP:03d}",
            "key", "upstream_reference_missing",
            f"{len(missing)} 个引用键未出现在 082 参考文献表：{missing[:6]}"))
    for item in _as_sequence(comparison.get("doi_mismatch")):
        payload = _as_mapping(item)
        key = _as_str(payload.get("key"))
        issues.append(_issue(
            f"U03-{key}", TARGET_REFERENCE, key, "doi",
            "upstream_doi_mismatch",
            f"本步 DOI {payload.get('ours')} 与 082 题录 "
            f"{payload.get('upstream')} 不一致"))
    return issues


# ---------------------------------------------------------------------------
# 12. 整包构建：分数、结论、问题、修订、统计、约束实测
# ---------------------------------------------------------------------------


def _fingerprint_payload(manuscript: Mapping[str, Any], policy: Policy,
                         idf: Mapping[str, Any],
                         reference_checks: Sequence[ReferenceCheck],
                         citation_checks: Sequence[CitationCheck],
                         issues: Sequence[FieldIssue],
                         revisions: Sequence[RevisionItem],
                         stats: Mapping[str, Any],
                         upstream: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "manuscript": {
            "title": _as_str(manuscript.get("title")),
            "venue": _as_str(manuscript.get("venue")),
            "language": _as_str(manuscript.get("language")),
            "version": _as_str(manuscript.get("version")),
        },
        "policy": policy.to_dict(),
        "idf_digest": sha256_obj({
            "document_total": _as_int(idf.get("document_total"), 0),
            "default_idf": _as_float(idf.get("default_idf"), 0.0),
            "table": _as_mapping(idf.get("table")),
        }),
        "references": [
            {"key": item.key, "doi": item.doi_normalized,
             "existence": item.existence.verdict,
             "support": item.support_verdict,
             "sha256_12": item.sha256_12}
            for item in reference_checks
        ],
        "citations": [
            {"citation_id": item.citation_id, "key": item.key,
             "verdict": item.support.verdict, "score": item.support.score,
             "sentence_sha256_12": item.sentence_sha256_12}
            for item in citation_checks
        ],
        "issues": [{"issue_id": item.issue_id, "code": item.code,
                    "severity": item.severity} for item in issues],
        "revisions": [item.revision_id for item in revisions],
        "stats": dict(stats),
        "upstream_sha256": _as_str(upstream.get("sha256")),
        "upstream_available": bool(upstream.get("available")),
        "verification_scope": VERIFICATION_SCOPE,
        "network_checked": False,
    }


def build_audit(parsed: ParsedInput, upstream: Mapping[str, Any], *,
                mode: str, generated_at: str) -> AuditBundle:
    """纯函数：解析结果 + 上游状态 → 核查整包（不读写文件）。"""
    policy = parsed.policy
    policy.validate()
    entries = list(parsed.references)
    references_by_key = parsed.reference_map()
    duplicate_keys: set[str] = set()
    seen_keys: set[str] = set()
    for entry in entries:
        if entry.key in seen_keys:
            duplicate_keys.add(entry.key)
        seen_keys.add(entry.key)
    duplicate_dois = detect_duplicate_dois(entries)

    evidence_sets = [tokenize_content(entry.evidence_text())
                     for entry in entries]
    idf = build_idf(evidence_sets)

    duplicate_citations = set(detect_duplicate_citations(parsed.citations))
    citation_checks: list[CitationCheck] = [
        build_citation_check(context, references_by_key, idf, policy,
                             duplicate=context.citation_id in duplicate_citations)
        for context in parsed.citations
    ]

    reference_checks: list[ReferenceCheck] = []
    reference_issues: list[FieldIssue] = []
    for entry in entries:
        check, issues = build_reference_check(
            entry, policy, duplicate_keys, duplicate_dois,
            [item for item in citation_checks if item.key == entry.key])
        reference_checks.append(check)
        reference_issues.extend(issues)

    citation_issues: list[FieldIssue] = []
    for check in citation_checks:
        for position, code in enumerate(check.issue_codes, 1):
            citation_issues.append(_issue(
                f"C{check.order:02d}-{position:02d}", TARGET_CITATION,
                check.key, _citation_field_for(code), code,
                _citation_detail(check, code)))

    ranks = first_appearance_ranks(parsed.citations)
    order_issues = citation_order_issues(entries, ranks)
    comparison = compare_upstream(upstream, entries)
    upstream_found = upstream_issues(upstream, comparison)

    issues: list[FieldIssue] = []
    issues.extend(reference_issues)
    issues.extend(citation_issues)
    issues.extend(order_issues)
    issues.extend(upstream_found)
    issues.append(_issue("G01-network", TARGET_GLOBAL, "verification_scope",
                         "network", "no_network_verification",
                         NETWORK_STATEMENT))
    issues.sort(key=lambda item: item.sort_key())

    revisions: list[RevisionItem] = []
    counter = 0
    for item in issues:
        if item.code in REVISION_EXCLUDED_CODES:
            continue
        counter += 1
        revisions.append(RevisionItem(
            revision_id=f"V{counter:03d}",
            target_type=item.target_type,
            target_key=item.target_key,
            issue_code=item.code,
            severity=item.severity,
            field_name=item.field_name,
            detail=item.detail,
            action=item.action,
            evidence=item.evidence,
        ))

    if len(reference_checks) != len(entries):
        raise AuditBuildError(
            f"逐条题录结论 {len(reference_checks)} 条与题录 {len(entries)} 条不一致")
    if len(citation_checks) != len(parsed.citations):
        raise AuditBuildError(
            f"逐条引用结论 {len(citation_checks)} 条与引用 "
            f"{len(parsed.citations)} 条不一致")

    stats = compute_stats(entries, reference_checks, citation_checks, issues,
                          revisions, idf, comparison)
    constraint_rows = evaluate_constraints(policy, stats)
    stats["constraint_total"] = len(constraint_rows)
    stats["constraint_failed"] = sum(1 for row in constraint_rows
                                     if not row.get("ok"))
    payload = _fingerprint_payload(parsed.manuscript, policy, idf,
                                  reference_checks, citation_checks, issues,
                                  revisions, stats, upstream)
    fingerprint = sha256_obj(payload)
    return AuditBundle(
        manuscript=dict(parsed.manuscript),
        policy=policy,
        idf=idf,
        reference_checks=reference_checks,
        citation_checks=citation_checks,
        issues=issues,
        revisions=revisions,
        stats=stats,
        constraint_rows=constraint_rows,
        upstream={"state": dict(upstream), "comparison": dict(comparison)},
        mode=mode,
        generated_at=generated_at,
        fingerprint=fingerprint,
        fingerprint_payload=payload,
    )


def _citation_field_for(code: str) -> str:
    mapping = {
        "citation_dangling": "key",
        "citation_marker_absent": "sentence",
        "citation_duplicate": "sentence",
        "citation_unsupported": "claim",
        "citation_weak": "claim",
        "citation_out_of_context": "claim",
        "citation_undetermined": "claim",
        "citation_polarity": "claim",
    }
    return mapping.get(code, "claim")


def _citation_detail(check: CitationCheck, code: str) -> str:
    support = check.support
    if code == "citation_dangling":
        return f"引用键 {check.key} 不在题录中（{check.citation_id}）"
    if code == "citation_marker_absent":
        return f"引用句未出现键 {check.key}：{check.sentence[:60]}"
    if code == "citation_duplicate":
        return "同一句重复引用同一键，计数会失真"
    if code == "citation_out_of_context":
        return (f"声称方向 {support.direction_claim:+d} 与证据方向 "
                f"{support.direction_evidence:+d} 相反，锚点 "
                f"{len(support.anchors)} 个")
    if code == "citation_unsupported":
        return (f"综合分 {support.score:.3f} 低于弱支持区间；"
                f"未命中词元 {support.detail.get('unmatched_tokens', [])[:6]}")
    if code == "citation_weak":
        return (f"综合分 {support.score:.3f} 落在弱支持区间；"
                f"覆盖 {support.coverage:.3f}，LCS {support.lcs_ratio:.3f}")
    if code == "citation_undetermined":
        return support.reason
    if code == "citation_polarity":
        return "声称与证据的否定词分布不一致，需核对原文上下文"
    return support.reason


def compute_stats(entries: Sequence[ReferenceEntry],
                  reference_checks: Sequence[ReferenceCheck],
                  citation_checks: Sequence[CitationCheck],
                  issues: Sequence[FieldIssue],
                  revisions: Sequence[RevisionItem],
                  idf: Mapping[str, Any],
                  comparison: Mapping[str, Any]) -> dict[str, Any]:
    """统计全部由逐条结论重新计数得到，不接受外部传入的汇总值。"""
    existence_counts = {verdict: 0 for verdict in EXISTENCE_VERDICTS}
    for item in reference_checks:
        existence_counts[item.existence.verdict] = \
            existence_counts.get(item.existence.verdict, 0) + 1
    support_counts = {verdict: 0 for verdict in SUPPORT_VERDICTS}
    for item in citation_checks:
        support_counts[item.support.verdict] = \
            support_counts.get(item.support.verdict, 0) + 1
    reference_support_counts = {verdict: 0
                                for verdict in REFERENCE_SUPPORT_VERDICTS}
    for item in reference_checks:
        reference_support_counts[item.support_verdict] = \
            reference_support_counts.get(item.support_verdict, 0) + 1
    doi_present = sum(1 for item in reference_checks
                      if item.existence.doi_present)
    doi_valid = sum(1 for item in reference_checks
                    if item.existence.doi_wellformed)
    citation_total = len(citation_checks)
    undetermined = support_counts.get(SUPPORT_UNDETERMINED, 0)
    negative = (support_counts.get(SUPPORT_UNSUPPORTED, 0)
                + support_counts.get(SUPPORT_CONTRADICTS, 0))
    scores = [item.support.score for item in citation_checks
              if item.support.verdict != SUPPORT_UNDETERMINED]
    severity_counts = {severity: 0 for severity in SEVERITY_SET}
    for item in issues:
        severity_counts[item.severity] = severity_counts.get(item.severity, 0) + 1
    author_unknown = sum(
        author_summary(entry.authors)["unknown_count"] for entry in entries)
    author_total = sum(len(entry.authors) for entry in entries)
    return {
        "reference_total": len(reference_checks),
        "citation_total": citation_total,
        "citation_key_total": len({item.key for item in citation_checks}),
        "doi_present_count": doi_present,
        "doi_valid_count": doi_valid,
        "doi_invalid_count": doi_present - doi_valid,
        "doi_missing_count": len(reference_checks) - doi_present,
        "doi_valid_rate": round(doi_valid / len(reference_checks), 6)
        if reference_checks else 0.0,
        "existence_counts": existence_counts,
        "existence_consistent_count":
            existence_counts.get(EXIST_LOCAL_CONSISTENT, 0),
        "existence_consistent_rate": round(
            existence_counts.get(EXIST_LOCAL_CONSISTENT, 0)
            / len(reference_checks), 6) if reference_checks else 0.0,
        "support_counts": support_counts,
        "reference_support_counts": reference_support_counts,
        "support_classified_rate": round(
            1.0 - undetermined / citation_total, 6) if citation_total else 0.0,
        "unsupported_rate": round(negative / citation_total, 6)
        if citation_total else 0.0,
        "out_of_context_total":
            support_counts.get(SUPPORT_CONTRADICTS, 0),
        "dangling_total": sum(1 for item in citation_checks
                              if not item.resolved),
        "marker_absent_total": sum(1 for item in citation_checks
                                   if not item.marker_present),
        "duplicate_citation_total": sum(
            1 for item in citation_checks
            if "citation_duplicate" in item.issue_codes),
        "uncited_total": sum(1 for item in reference_checks
                             if item.cited_count == 0),
        "author_total": author_total,
        "author_unrecognized_total": author_unknown,
        "author_recognized_rate": round(
            1.0 - author_unknown / author_total, 6) if author_total else 0.0,
        "needs_revision_total": sum(1 for item in reference_checks
                                    if item.needs_revision),
        "score_mean": mean_or_zero(scores),
        "score_min": min_or_none(scores),
        "score_max": max_or_none(scores),
        "idf_vocabulary": _as_int(idf.get("vocabulary"), 0),
        "idf_document_total": _as_int(idf.get("document_total"), 0),
        "idf_default": round(_as_float(idf.get("default_idf"), 0.0), 6),
        "error_total": severity_counts[SEVERITY_ERROR],
        "warning_total": severity_counts[SEVERITY_WARNING],
        "info_total": severity_counts[SEVERITY_INFO],
        "issue_total": len(issues),
        "revision_total": len(revisions),
        "upstream_available": bool(comparison.get("available")),
        "upstream_matched_keys": len(_as_sequence(
            comparison.get("matched_keys"))),
        "upstream_missing_keys": len(_as_sequence(
            comparison.get("missing_in_upstream"))),
        "upstream_doi_mismatch": len(_as_sequence(
            comparison.get("doi_mismatch"))),
        "network_checked": False,
        "verification_scope": VERIFICATION_SCOPE,
    }


def _constraint_row(name: str, scope: str, measured: float,
                    lower: float | None, upper: float | None) -> dict[str, Any]:
    value = float(measured)
    low_ok = True if lower is None else value >= float(lower) - 1e-9
    high_ok = True if upper is None else value <= float(upper) + 1e-9
    if low_ok and high_ok:
        status = "ok"
    elif not low_ok:
        status = "below_lower"
    else:
        status = "above_upper"
    return {
        "constraint": name,
        "scope": scope,
        "lower": None if lower is None else round(float(lower), 6),
        "upper": None if upper is None else round(float(upper), 6),
        "measured": round(value, 6),
        "status": status,
        "ok": bool(low_ok and high_ok),
    }


def recompute_constraint(row: Mapping[str, Any]) -> tuple[bool, str]:
    """由 measured / lower / upper 重算约束是否通过及其状态字。"""
    measured = _as_float(row.get("measured"), 0.0)
    lower_raw = row.get("lower")
    upper_raw = row.get("upper")
    lower = None if lower_raw is None else _as_float(lower_raw, 0.0)
    upper = None if upper_raw is None else _as_float(upper_raw, 0.0)
    low_ok = True if lower is None else measured >= lower - 1e-9
    high_ok = True if upper is None else measured <= upper + 1e-9
    if low_ok and high_ok:
        status = "ok"
    elif not low_ok:
        status = "below_lower"
    else:
        status = "above_upper"
    return bool(low_ok and high_ok), status


def evaluate_constraints(policy: Policy,
                         stats: Mapping[str, Any]) -> list[dict[str, Any]]:
    """约束实测表：每行都可由 JSON 中的 measured/lower/upper 复算状态。"""
    rows: list[dict[str, Any]] = []
    rows.append(_constraint_row(
        "reference_total", "references",
        _as_int(stats.get("reference_total"), 0),
        policy.min_references, None))
    rows.append(_constraint_row(
        "citation_total", "citations",
        _as_int(stats.get("citation_total"), 0), 1, None))
    rows.append(_constraint_row(
        "doi_valid_rate", "references",
        _as_float(stats.get("doi_valid_rate"), 0.0),
        policy.min_doi_valid_rate, 1.0))
    rows.append(_constraint_row(
        "existence_consistent_rate", "references",
        _as_float(stats.get("existence_consistent_rate"), 0.0),
        policy.min_existence_consistent_rate, 1.0))
    rows.append(_constraint_row(
        "support_classified_rate", "citations",
        _as_float(stats.get("support_classified_rate"), 0.0),
        policy.min_support_classified_rate, 1.0))
    rows.append(_constraint_row(
        "unsupported_rate", "citations",
        _as_float(stats.get("unsupported_rate"), 0.0),
        0.0, policy.max_unsupported_rate))
    rows.append(_constraint_row(
        "out_of_context_total", "citations",
        _as_int(stats.get("out_of_context_total"), 0),
        0, policy.max_out_of_context))
    rows.append(_constraint_row(
        "dangling_total", "citations",
        _as_int(stats.get("dangling_total"), 0),
        0, policy.max_dangling))
    rows.append(_constraint_row(
        "uncited_total", "references",
        _as_int(stats.get("uncited_total"), 0),
        0, policy.max_uncited))
    rows.append(_constraint_row(
        "error_issue_total", "issues",
        _as_int(stats.get("error_total"), 0),
        0, policy.max_error_issues))
    rows.append(_constraint_row(
        "warning_issue_total", "issues",
        _as_int(stats.get("warning_total"), 0),
        0, policy.max_warning_issues))
    rows.append(_constraint_row(
        "revision_total", "issues",
        _as_int(stats.get("revision_total"), 0),
        0, policy.max_revision_items))
    return rows


# ---------------------------------------------------------------------------
# 13. 渲染：逐条明细 CSV、修订清单 CSV、Markdown 报告
# ---------------------------------------------------------------------------


def detail_rows(bundle: AuditBundle) -> list[dict[str, Any]]:
    """逐条引用明细（一篇一行），字段与 DETAIL_FIELDS 一致。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.citation_checks:
        rows.append({
            "citation_id": item.citation_id,
            "key": item.key,
            "section": item.section,
            "resolved": 1 if item.resolved else 0,
            "marker_present": 1 if item.marker_present else 0,
            "support_verdict": item.support.verdict,
            "score": f"{item.support.score:.6f}",
            "coverage": f"{item.support.coverage:.6f}",
            "weighted_coverage": f"{item.support.weighted_coverage:.6f}",
            "lcs_ratio": f"{item.support.lcs_ratio:.6f}",
            "anchor_count": len(item.support.anchors),
            "out_of_context": 1 if item.support.out_of_context else 0,
            "polarity_divergence": 1 if item.support.polarity_divergence else 0,
            "needs_revision": 1 if item.needs_revision else 0,
            "sentence_sha256_12": item.sentence_sha256_12,
        })
    return rows


def reference_rows(bundle: AuditBundle) -> list[dict[str, Any]]:
    """逐条题录明细（供主产物读者与验收复算使用）。"""
    rows: list[dict[str, Any]] = []
    for item in bundle.reference_checks:
        rows.append({
            "key": item.key,
            "index": item.index,
            "existence_verdict": item.existence.verdict,
            "support_verdict": item.support_verdict,
            "doi_normalized": item.doi_normalized,
            "year": "" if item.year is None else item.year,
            "cited_count": item.cited_count,
            "best_score": "" if item.best_score is None
            else f"{item.best_score:.6f}",
            "worst_score": "" if item.worst_score is None
            else f"{item.worst_score:.6f}",
            "issue_codes": "；".join(item.issue_codes),
            "needs_revision": 1 if item.needs_revision else 0,
        })
    return rows


def revision_rows(bundle: AuditBundle) -> list[dict[str, Any]]:
    return [item.to_dict() for item in bundle.revisions]


def issue_rows(bundle: AuditBundle) -> list[dict[str, Any]]:
    return [item.to_dict() for item in bundle.issues]


def _issue_table(issues: Sequence[FieldIssue]) -> str:
    return io.markdown_table(
        ["ID", "目标", "键", "字段", "代码", "严重度", "说明", "建议动作"],
        [[item.issue_id, item.target_type, item.target_key,
          FIELD_LABELS.get(item.field_name, item.field_name), item.code,
          item.severity, item.detail, item.action]
         for item in issues])


def _constraint_table(rows: Sequence[Mapping[str, Any]]) -> str:
    return io.markdown_table(
        ["约束", "范围", "下界", "上界", "实测", "状态"],
        [[row.get("constraint"), row.get("scope"),
          "" if row.get("lower") is None else row.get("lower"),
          "" if row.get("upper") is None else row.get("upper"),
          row.get("measured"),
          "通过" if row.get("ok") else row.get("status")]
         for row in rows])


def render_markdown(bundle: AuditBundle, ctx: Any | None = None) -> str:
    """主报告：分节、可机器复读（HTML 注释标记）、不含任何新结论。"""
    policy = bundle.policy
    stats = bundle.stats
    upstream_state = _as_mapping(bundle.upstream.get("state"))
    comparison = _as_mapping(bundle.upstream.get("comparison"))
    lines: list[str] = []

    def add(text: str = "") -> None:
        lines.append(text)

    add("# 步骤 084 · 引用核查报告（citation_verification）")
    add()
    add("> 规格来源：`steps_data.py` num=84"
        "（职责：逐条核查引用真实性与支持度）。")
    add("> 本文件由 `s084_citation_verification.py` 依据输入题录与正文引用"
        "计算生成；程序不新增研究结论，也不改正输入。")
    add(f"> 核查口径：`{VERIFICATION_SCOPE}`；"
        f"**{NETWORK_STATEMENT}**。")
    if bundle.mode == "selftest":
        add(f"> 材料性质：{SELFTEST_NOTICE}（自检产物，不是研究证据）。")
    else:
        add("> 材料性质：研究者录入的题录与正文引用；结论须作者复核。")
    title = _as_str(bundle.manuscript.get("title"))
    venue = _as_str(bundle.manuscript.get("venue"))
    if title:
        add(f"> 稿件题名：{title}")
    if venue:
        add(f"> 目标刊物/会议：{venue}")
    add(f"> 核查指纹（SHA-256 前 16 位）：`{bundle.fingerprint[:16]}`")
    add()

    # ---- 1. 概览 ----
    add("## 1. 概览")
    add()
    add(io.markdown_table(
        ["项目", "值"],
        [["题录条数", stats["reference_total"]],
         ["正文引用条数", stats["citation_total"]],
         ["涉及引用键", stats["citation_key_total"]],
         ["DOI 合规率", f"{stats['doi_valid_rate']:.3f}"],
         ["存在性自洽率", f"{stats['existence_consistent_rate']:.3f}"],
         ["支持度可判定率", f"{stats['support_classified_rate']:.3f}"],
         ["不支持占比", f"{stats['unsupported_rate']:.3f}"],
         ["断章取义检出", stats["out_of_context_total"]],
         ["悬空引用", stats["dangling_total"]],
         ["未被引用题录", stats["uncited_total"]],
         ["修订项", stats["revision_total"]],
         ["阻断/提示/信息", f"{stats['error_total']}/"
                            f"{stats['warning_total']}/"
                            f"{stats['info_total']}"],
         ["联网核验", "否（环境无网络）"]]))
    add()

    # ---- 2. 存在性 ----
    add("## 2. 存在性核查（逐条）")
    add()
    add("存在性结论只描述本地元数据自洽程度：DOI 结构、必填字段、年份区间。")
    add("**本报告未联网核验**，故不出现“已核实存在”一类判定。")
    add()
    add(MD_EXISTENCE_BEGIN)
    add(io.markdown_table(
        ["#", "引用键", "年份", "DOI", "DOI 合规", "存在性结论", "说明"],
        [[item.index, item.key,
          "" if item.year is None else item.year,
          item.doi or "（无）",
          "是" if item.existence.doi_wellformed else "否",
          EXISTENCE_LABELS.get(item.existence.verdict,
                               item.existence.verdict),
          item.existence.statement]
         for item in bundle.reference_checks]))
    add(MD_EXISTENCE_END)
    add()
    existence_counts = _as_mapping(stats.get("existence_counts"))
    add(io.markdown_table(
        ["存在性结论", "条数"],
        [[EXISTENCE_LABELS.get(verdict, verdict),
          existence_counts.get(verdict, 0)]
         for verdict in EXISTENCE_VERDICTS]))
    add()

    # ---- 3. 支持度 ----
    add("## 3. 支持度核查（每条正文引用）")
    add()
    add("综合分 = "
        f"{policy.weight_weighted:.2f}×IDF 加权覆盖 + "
        f"{policy.weight_coverage:.2f}×词元覆盖 + "
        f"{policy.weight_lcs:.2f}×LCS 比率；"
        f"支持阈值 {policy.support_threshold:.2f}，"
        f"弱支持下限 {policy.weak_threshold:.2f}。")
    add()
    add(MD_SUPPORT_BEGIN)
    add(io.markdown_table(
        ["引用", "键", "章节", "解析", "标记", "结论", "综合分", "覆盖",
         "加权覆盖", "LCS", "锚点", "理由"],
        [[item.citation_id, item.key, item.section or "—",
          "是" if item.resolved else "否",
          "是" if item.marker_present else "否",
          SUPPORT_LABELS.get(item.support.verdict, item.support.verdict),
          f"{item.support.score:.3f}",
          f"{item.support.coverage:.3f}",
          f"{item.support.weighted_coverage:.3f}",
          f"{item.support.lcs_ratio:.3f}",
          len(item.support.anchors),
          item.support.reason]
         for item in bundle.citation_checks]))
    add(MD_SUPPORT_END)
    add()
    support_counts = _as_mapping(stats.get("support_counts"))
    add(io.markdown_table(
        ["支持度结论", "条数"],
        [[SUPPORT_LABELS.get(verdict, verdict),
          support_counts.get(verdict, 0)]
         for verdict in SUPPORT_VERDICTS]))
    add()

    # ---- 4. 逐条题录汇总 ----
    add("## 4. 题录汇总（存在性 + 支持度 + 修订）")
    add()
    add(io.markdown_table(
        ["#", "引用键", "标题", "被引", "存在性", "支持度", "最优分",
         "最差分", "需修订"],
        [[item.index, item.key, item.title[:60],
          item.cited_count,
          EXISTENCE_LABELS.get(item.existence.verdict,
                               item.existence.verdict),
          SUPPORT_LABELS.get(item.support_verdict, item.support_verdict),
          "—" if item.best_score is None else f"{item.best_score:.3f}",
          "—" if item.worst_score is None else f"{item.worst_score:.3f}",
          "是" if item.needs_revision else "否"]
         for item in bundle.reference_checks]))
    add(f"逐条引用明细见 `{ARTIFACT_DETAILS}`；"
        f"主产物结构见 `{ARTIFACT_JSON}`。")
    add()

    # ---- 5. 修订清单 ----
    add("## 5. 修订清单（格式错误 / 弱支持 / 不支持 / 断章取义 / 一致性）")
    add()
    add(f"共 {len(bundle.revisions)} 项，其中阻断 "
        f"{sum(1 for item in bundle.revisions if item.severity == SEVERITY_ERROR)}"
        f" 项。完整字段见 `{ARTIFACT_REVISIONS}`。")
    add()
    if bundle.revisions:
        add(io.markdown_table(
            ["ID", "目标", "键", "代码", "严重度", "说明", "建议动作"],
            [[item.revision_id, item.target_type, item.target_key,
              item.issue_code, item.severity, item.detail, item.action]
             for item in bundle.revisions]))
    else:
        add("本次没有需要修订的项。")
    add()

    # ---- 6. 全量问题 ----
    add("## 6. 问题清单（含不进入修订清单的口径说明项）")
    add()
    add(f"合计 {len(bundle.issues)} 项：阻断 {stats['error_total']}、"
        f"提示 {stats['warning_total']}、信息 {stats['info_total']}。")
    add()
    if bundle.issues:
        add(_issue_table(bundle.issues))
    else:
        add("本次未发现任何问题项。")
    add()

    # ---- 7. 约束实测 ----
    add("## 7. 约束实测（可逐行复算）")
    add()
    add(_constraint_table(bundle.constraint_rows))
    add(f"约束 {len(bundle.constraint_rows)} 项，未通过 "
        f"{stats['constraint_failed']} 项。")
    add()

    # ---- 8. 上游与血缘 ----
    add("## 8. 上游 082 对照与数据来源")
    add()
    if upstream_state.get("available"):
        add(io.markdown_table(
            ["项目", "值"],
            [["上游步骤", f"{UPSTREAM_STEP:03d} {UPSTREAM_LABEL}"],
             ["主产物", _as_str(upstream_state.get("main_artifact"))],
             ["参考文献表", _as_str(upstream_state.get("path"))],
             ["行数", upstream_state.get("rows", 0)],
             ["SHA-256", _as_str(upstream_state.get("sha256"))],
             ["键匹配", len(_as_sequence(comparison.get("matched_keys")))],
             ["本步有而上游无",
              len(_as_sequence(comparison.get("missing_in_upstream")))],
             ["上游有而本步无",
              len(_as_sequence(comparison.get("extra_in_upstream")))],
             ["DOI 不一致",
              len(_as_sequence(comparison.get("doi_mismatch")))]]))
        missing = _as_sequence(comparison.get("missing_in_upstream"))
        if missing:
            add(f"- 本步有而上游缺的键：{'；'.join(_as_str(item) for item in missing)}")
        extra = _as_sequence(comparison.get("extra_in_upstream"))
        if extra:
            add(f"- 上游有而本步缺的键：{'；'.join(_as_str(item) for item in extra)}")
    else:
        add(f"- 082 参考文献不可用："
            f"{_as_str(upstream_state.get('reason')) or '未读取'}")
        add("- 上游缺失不影响本步逐条核查，但“与上游对照”一项按不可用记录。")
    add()
    if ctx is not None:
        origins = list(getattr(ctx, "data_origins", []) or [])
        if origins:
            add(io.markdown_table(
                ["输入", "路径", "来源", "SHA-256"],
                [[item.get("name"), item.get("path"), item.get("origin"),
                  item.get("sha256")] for item in origins]))
        else:
            add("- 本次未读取输入材料（不应发生：输入为必需项）。")
        add()

    # ---- 9. 局限 ----
    add("## 9. 口径与局限（如实写出）")
    add()
    add("- 未联网核验：DOI 格式合法不等于 DOI 已注册，也不等于该文献存在；"
        "外部确认需在联网环境另行执行。")
    add("- 支持度是词元重合 + 方向词的规则判定，可能漏判同义改写、"
        "也可能把术语密集的短句判得偏高；结论用于筛查，不替代同行评议。")
    add("- 否定词与方向词按词表匹配，中文分词采用二元组，"
        "对跨句指代与长距离语义不敏感。")
    add("- 断章取义检查只覆盖“方向相反且共享锚点”的情形；"
        "更隐蔽的语境偏移需人工阅读原文。")
    add("- 证据文本仅来自输入给出的标题/关键词/摘要；缺失时判“无法判断”，"
        "不推测内容。")
    add()

    # ---- 10. 复现 ----
    add("## 10. 复现命令")
    add()
    add("```bash")
    add("python -m research_agent run 084 --selftest")
    add("python 084_citation_verification/s084_citation_verification.py --self-test")
    add("```")
    add()
    text = "\n".join(lines)
    blocks = parse_markdown_blocks(text)
    if not blocks["existence"] or not blocks["support"]:
        raise RenderError("报告缺少存在性/支持度机器段落，拒绝写出不完整产物")
    return text


def _extract_block(markdown: str, begin: str, end: str) -> str:
    start = markdown.find(begin)
    if start < 0:
        return ""
    start += len(begin)
    stop = markdown.find(end, start)
    if stop < 0:
        return ""
    return markdown[start:stop].strip()


def parse_markdown_blocks(markdown: str) -> dict[str, str]:
    """从报告取回存在性与支持度两个机器段落，供验收独立复算。"""
    return {
        "existence": _extract_block(markdown, MD_EXISTENCE_BEGIN,
                                    MD_EXISTENCE_END),
        "support": _extract_block(markdown, MD_SUPPORT_BEGIN, MD_SUPPORT_END),
    }


# ---------------------------------------------------------------------------
# 14. 产物载荷：主 JSON、自测记录、核验记录与盘上复核
# ---------------------------------------------------------------------------


def render_payload(bundle: AuditBundle, ctx: Any | None = None) -> dict[str, Any]:
    payload = bundle.to_dict()
    origins = list(getattr(ctx, "data_origins", []) or []) if ctx else []
    payload["provenance"] = {
        "input_name": INPUT_NAME,
        "mode": bundle.mode,
        "data_origins": origins,
    }
    payload["technical_summary"] = {
        "reference_rows": reference_rows(bundle),
        "detail_rows": detail_rows(bundle),
    }
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "total": len(cases),
        "passed": sum(1 for case in cases if case.get("passed")),
        "failed": sum(1 for case in cases if not case.get("passed")),
        "cases": [dict(case) for case in cases],
    }


def verify_artifacts(store: Any, bundle: AuditBundle) -> dict[str, Any]:
    """从盘上产物重新解析，核对与内存结果是否一致（不复用内存对象）。"""
    record: dict[str, Any] = {
        "json_readable": False,
        "markdown_readable": False,
        "detail_csv_readable": False,
        "revision_csv_readable": False,
        "fingerprint_matches": False,
        "reference_count_matches": False,
        "citation_count_matches": False,
        "existence_block_has_all_keys": False,
        "detail_rows_match": False,
    }
    try:
        data = io.read_json(store.resolve(ARTIFACT_JSON))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["json_error"] = f"{type(exc).__name__}: {exc}"
        return record
    record["json_readable"] = isinstance(data, dict)
    if not isinstance(data, dict):
        return record
    payload = data.get("fingerprint_payload")
    record["fingerprint_matches"] = bool(payload) and (
        sha256_obj(payload) == _as_str(data.get("fingerprint"))
        == bundle.fingerprint)
    record["reference_count_matches"] = (
        len(_as_sequence(data.get("references")))
        == len(bundle.reference_checks))
    record["citation_count_matches"] = (
        len(_as_sequence(data.get("citations")))
        == len(bundle.citation_checks))
    markdown = ""
    try:
        markdown = store.read_text(ARTIFACT_MD)
        record["markdown_readable"] = True
    except (FileNotFoundError, OSError, UnicodeDecodeError) as exc:
        record["markdown_error"] = f"{type(exc).__name__}: {exc}"
    blocks = parse_markdown_blocks(markdown)
    record["existence_block_has_all_keys"] = bool(blocks["existence"]) and all(
        item.key in blocks["existence"] for item in bundle.reference_checks)
    try:
        detail_csv = io.read_csv(store.resolve(ARTIFACT_DETAILS))
        record["detail_csv_readable"] = True
        record["detail_rows_match"] = (
            len(detail_csv) == len(bundle.citation_checks)
            and all(
                row.get("support_verdict") == item.support.verdict
                and row.get("citation_id") == item.citation_id
                for row, item in zip(detail_csv, bundle.citation_checks)))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["detail_error"] = f"{type(exc).__name__}: {exc}"
    try:
        revision_csv = io.read_csv(store.resolve(ARTIFACT_REVISIONS))
        record["revision_csv_readable"] = True
        record["revision_rows_match"] = (
            len(revision_csv) == len(bundle.revisions))
    except (FileNotFoundError, OSError, ValueError) as exc:
        record["revision_error"] = f"{type(exc).__name__}: {exc}"
    return record


def render_verification_payload(bundle: AuditBundle, ctx: Any,
                                artifact_records: Sequence[Mapping[str, Any]],
                                recomputed: Mapping[str, Any],
                                ) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "mode": ctx.mode,
        "generated_at": io.utc_now_iso(),
        "verification_scope": VERIFICATION_SCOPE,
        "network_checked": False,
        "network_statement": NETWORK_STATEMENT,
        "requires_human": False,
        "artifacts": [dict(item) for item in artifact_records],
        "recomputed_from_artifacts": dict(recomputed),
        "summary": {
            "reference_total": bundle.stats["reference_total"],
            "citation_total": bundle.stats["citation_total"],
            "doi_valid_rate": bundle.stats["doi_valid_rate"],
            "existence_consistent_rate":
                bundle.stats["existence_consistent_rate"],
            "support_classified_rate":
                bundle.stats["support_classified_rate"],
            "unsupported_rate": bundle.stats["unsupported_rate"],
            "revision_total": bundle.stats["revision_total"],
            "error_total": bundle.stats["error_total"],
            "warning_total": bundle.stats["warning_total"],
        },
        "upstream": bundle.upstream,
        "fingerprint": bundle.fingerprint,
    }


# ---------------------------------------------------------------------------
# 15. 输入装载（必需输入；上游 082 为可选）
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> dict[str, Any]:
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise CitationSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(data).__name__}")
    return dict(data)


# ---------------------------------------------------------------------------
# 16. 内嵌自测夹具（合成材料，仅用于验证代码路径）与自测
# ---------------------------------------------------------------------------


def _selftest_payload() -> dict[str, Any]:
    """构造自检输入：6 条题录 + 9 条正文引用（全部为合成材料）。

    文本刻意写成"声称是摘要片段"的形态，用于验证支持度判定的高分区；
    低分与矛盾分支在 self_test() 里用改写的输入单独覆盖。
    """
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "manuscript": {
            "title": "合成自检：引用核查输入",
            "venue": "自检用虚拟刊物",
            "language": "zh",
            "version": "v1",
        },
        "policy": {
            "min_references": 1,
            "require_doi": True,
            "require_journal": True,
            "year_min": 1900,
            "year_max": 2026,
            "support_threshold": 0.62,
            "weak_threshold": 0.30,
            "anchor_overlap_min": 2,
            "min_doi_valid_rate": 1.0,
            "min_existence_consistent_rate": 1.0,
            "min_support_classified_rate": 1.0,
            "max_unsupported_rate": 0.0,
            "max_out_of_context": 0,
            "max_dangling": 0,
            "max_uncited": 0,
            "max_error_issues": 0,
            "max_warning_issues": 12,
            "max_revision_items": 40,
        },
        "references": [
            {
                "key": "syn2021seg",
                "number": 1,
                "authors": ["Li M", "Zhao Q"],
                "title": "半监督分割的一致性正则训练流程",
                "year": 2021,
                "doi": "10.1000/syn.2021.0001",
                "journal": "合成期刊甲",
                "volume": "12",
                "pages": "101-118",
                "type": "journal",
                "abstract": ("在标注稀缺条件下引入一致性正则与伪标签筛选，"
                             "可保持分割一致性；伪标签噪声会累积并影响训练稳定性。"),
            },
            {
                "key": "syn2022eval",
                "number": 2,
                "authors": ["Chen R"],
                "title": "分割评测口径与标注预算的对照观察",
                "year": 2022,
                "doi": "10.1000/syn.2022.0002",
                "journal": "合成期刊乙",
                "volume": "8",
                "pages": "55-70",
                "type": "journal",
                "abstract": ("评测口径差异会放大跨中心比较的方差；"
                             "标注预算下降时指标波动上升。"),
            },
            {
                "key": "syn2020survey",
                "number": 3,
                "authors": ["Wang H", "Xu J", "Lin Y"],
                "title": "医学影像分割方法综述",
                "year": 2020,
                "doi": "10.1000/syn.2020.0003",
                "journal": "合成综述刊",
                "volume": "",
                "pages": "1-40",
                "type": "journal",
                "abstract": ("综述比较全监督与半监督分割路线，"
                             "指出跨中心迁移缺少系统比较。"),
            },
            {
                "key": "syn2023unc",
                "number": 4,
                "authors": ["Zhang"],
                "title": "不确定性估计在伪标签筛选中的作用",
                "year": 2023,
                "doi": "10.1000/syn.2023.0004",
                "journal": "合成期刊丙",
                "volume": "5",
                "pages": "210-225",
                "type": "journal",
                "abstract": ("以不确定性估计筛选伪标签可降低噪声累积，"
                             "但在极端标注比例下收益有限。"),
            },
            {
                "key": "syn2019base",
                "number": 5,
                "authors": ["Gao L", "He Y"],
                "title": "全监督分割的基线配置与复现要点",
                "year": 2019,
                "doi": "10.1000/syn.2019.0005",
                "journal": "合成期刊丁",
                "volume": "3",
                "pages": "12-29",
                "type": "journal",
                "abstract": ("全监督分割依赖大规模像素级标注，标注成本较高；"
                             "基线配置影响复现结果。"),
            },
            {
                "key": "syn2024robust",
                "number": 6,
                "authors": ["Zhou K"],
                "title": "跨中心验证的分割鲁棒性观察.",
                "year": 2024,
                "doi": "10.1000/syn.2024.0006",
                "journal": "合成期刊戊",
                "volume": "9",
                "pages": "77-93",
                "type": "journal",
                "abstract": ("跨中心验证显示分割一致性随中心差异变化，"
                             "需要同时报告标注预算。"),
            },
        ],
        "citations": [
            {
                "citation_id": "c01",
                "key": "syn2021seg",
                "section": "引言",
                "sentence": ("在标注稀缺条件下，一致性正则与伪标签筛选可以"
                             "保持分割一致性 [syn2021seg]。"),
                "claim": "一致性正则与伪标签筛选可以保持分割一致性",
            },
            {
                "citation_id": "c02",
                "key": "syn2021seg",
                "section": "讨论",
                "sentence": ("伪标签噪声会累积并影响训练稳定性 [syn2021seg]。"),
                "claim": "伪标签噪声会累积并影响训练稳定性",
            },
            {
                "citation_id": "c03",
                "key": "syn2022eval",
                "section": "方法",
                "sentence": ("评测口径差异会放大跨中心比较的方差 [syn2022eval]。"),
                "claim": "评测口径差异会放大跨中心比较的方差",
            },
            {
                "citation_id": "c04",
                "key": "syn2020survey",
                "section": "引言",
                "sentence": ("综述比较全监督与半监督分割路线 [syn2020survey]。"),
                "claim": "综述比较全监督与半监督分割路线",
            },
            {
                "citation_id": "c05",
                "key": "syn2023unc",
                "section": "方法",
                "sentence": ("不确定性估计筛选伪标签可降低噪声累积 [syn2023unc]。"),
                "claim": "不确定性估计筛选伪标签可降低噪声累积",
            },
            {
                "citation_id": "c06",
                "key": "syn2019base",
                "section": "引言",
                "sentence": ("全监督分割依赖大规模像素级标注 [syn2019base]。"),
                "claim": "全监督分割依赖大规模像素级标注",
            },
            {
                "citation_id": "c07",
                "key": "syn2024robust",
                "section": "结果",
                "sentence": ("跨中心验证显示分割一致性随中心差异变化 [syn2024robust]。"),
                "claim": "跨中心验证显示分割一致性随中心差异变化",
            },
            {
                "citation_id": "c08",
                "key": "syn2022eval",
                "section": "结果",
                "sentence": ("标注预算下降时指标波动上升 [syn2022eval]。"),
                "claim": "标注预算下降时指标波动上升",
            },
            {
                "citation_id": "c09",
                "key": "syn2024robust",
                "section": "讨论",
                "sentence": ("跨中心比较需要同时报告标注预算 [syn2024robust]。"),
                "claim": "需要同时报告标注预算",
            },
        ],
    }


def _upstream_state_available() -> dict[str, Any]:
    """自测用的上游状态：声称 082 参考文献表可用（合成对照值）。"""
    return {
        "available": True,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "082_full_draft_v1/outputs/082_draft_v1.pdf",
        "path": "082_full_draft_v1/outputs/082_references.csv",
        "rows": 2,
        "keys": ["a2020", "b2021"],
        "dois": {"a2020": "10.1000/syn2021.0001",
                 "b2021": "10.1000/syn2022.0002"},
        "sha256": "0" * 64,
        "reason": "自测合成上游状态",
    }


def _upstream_state_missing() -> dict[str, Any]:
    return {
        "available": False,
        "step": UPSTREAM_STEP,
        "label": UPSTREAM_LABEL,
        "main_artifact": "",
        "path": "",
        "rows": 0,
        "keys": [],
        "dois": {},
        "sha256": "",
        "reason": "自测未提供上游产物",
    }


def _clone(payload: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _bundle_from(payload: Mapping[str, Any], *,
                 upstream: Mapping[str, Any] | None = None,
                 mode: str = "selftest",
                 generated_at: str = "2026-01-01T00:00:00+00:00",
                 ) -> AuditBundle:
    parsed = parse_input(payload)
    state = dict(upstream) if upstream is not None \
        else _upstream_state_missing()
    return build_audit(parsed, state, mode=mode, generated_at=generated_at)


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一个自测用例；tolerance>0 时按数值容差比较。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _raises(exc_type: type[BaseException], func: Any, *args: Any,
            **kwargs: Any) -> dict[str, Any]:
    """断言某个调用会抛出指定异常；不抛或抛错类型都算失败。"""
    label = getattr(func, "__name__", "call")
    try:
        func(*args, **kwargs)
    except exc_type:
        return {"name": f"raises_{exc_type.__name__}_{label}", "passed": True,
                "actual": exc_type.__name__, "expected": exc_type.__name__}
    except BaseException as exc:  # noqa: BLE001
        return {"name": f"raises_{exc_type.__name__}_{label}", "passed": False,
                "actual": type(exc).__name__, "expected": exc_type.__name__}
    return {"name": f"raises_{exc_type.__name__}_{label}", "passed": False,
            "actual": "no exception", "expected": exc_type.__name__}


def self_test() -> list[dict[str, Any]]:
    """确定性自测：文本内核、DOI/作者/年份/页码、支持度四分支、模型往返。"""
    cases: list[dict[str, Any]] = []
    base = _selftest_payload()
    banner = _bundle_from(base, upstream=_upstream_state_available())

    # ---- 规格常量 ----
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("artifact_matches_spec", ARTIFACT_JSON,
                       spec_of(STEP_NUM).artifact_rel))
    cases.append(_case("existence_verdict_count", len(EXISTENCE_VERDICTS), 6))
    cases.append(_case("support_verdict_count", len(SUPPORT_VERDICTS), 5))
    cases.append(_case("severity_order_error_first",
                       sorted([SEVERITY_INFO, SEVERITY_ERROR,
                               SEVERITY_WARNING],
                              key=lambda item: SEVERITY_ORDER[item]),
                       [SEVERITY_ERROR, SEVERITY_WARNING, SEVERITY_INFO]))

    # ---- 文本内核（含已知参考值） ----
    cases.append(_case("normalize_space_collapses",
                       normalize_space("  a \n\t b "), "a b"))
    cases.append(_case("fold_width_fullwidth", fold_width("ＡＢＣ１２３"),
                       "ABC123"))
    cases.append(_case("levenshtein_kitten", levenshtein("kitten", "sitting"),
                       3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("sequence_ratio_one_edit",
                       round(sequence_ratio("abcd", "abce"), 6), 0.75))
    cases.append(_case("lcs_length_known", lcs_length("abcde", "abfde"), 4))
    cases.append(_case("lcs_ratio_known", lcs_ratio("abcde", "abfde"), 0.8))
    cases.append(_case("lcs_ratio_empty", lcs_ratio("", "abc"), 0.0))
    cases.append(_case("jaccard_identical", jaccard({"a", "b"}, {"a", "b"}),
                       1.0))
    cases.append(_case("jaccard_disjoint", jaccard({"a"}, {"b"}), 0.0))
    cases.append(_case("tokenize_cjk_bigrams",
                       tokenize_content("分割一致性"),
                       ["分割", "割一", "一致", "致性"]))
    cases.append(_case("tokenize_latin_stopwords",
                       tokenize_content("the Dice score"), ["dice", "score"]))
    cases.append(_case("text_metrics_effective_known",
                       text_metrics("本文方法在 3 个数据集上达到 0.83。")[
                           "effective_length"], 14))
    cases.append(_case("unique_preserving_order",
                       unique_preserving_order(["b", "a", "b", "c"]),
                       ["b", "a", "c"]))

    # ---- DOI ----
    cases.append(_case("doi_valid_short", validate_doi("10.1000/abc"), True))
    cases.append(_case("doi_valid_dotted", validate_doi("10.1234/xyz.2025"),
                       True))
    cases.append(_case("doi_invalid_no_slash", validate_doi("10.1000"), False))
    cases.append(_case("doi_invalid_registrant", validate_doi("10.12/abc"),
                       False))
    cases.append(_case("doi_invalid_empty", validate_doi(""), False))
    cases.append(_case("doi_invalid_cjk", validate_doi("10.1000/中文"), False))
    cases.append(_case("doi_invalid_whitespace",
                       validate_doi("10.1000/ab cd"), False))
    cases.append(_case("normalize_doi_strips_url",
                       normalize_doi("https://doi.org/10.1000/ABC"),
                       "10.1000/abc"))
    cases.append(_case("normalize_doi_strips_label",
                       normalize_doi("DOI: 10.1000/XYZ"), "10.1000/xyz"))
    cases.append(_case("doi_diagnostics_missing_codes",
                       doi_diagnostics("")["codes"], ["doi_missing"]))
    cases.append(_case("doi_diagnostics_registrant",
                       doi_diagnostics("10.1000/abc")["registrant"], "1000"))
    cases.append(_case("doi_diagnostics_wellformed",
                       doi_diagnostics("10.1000/abc")["wellformed"], True))

    # ---- 作者 ----
    cases.append(_case("parse_authors_string",
                       parse_authors("Li M; Zhao Q")["authors"],
                       ["Li M", "Zhao Q"]))
    cases.append(_case("parse_authors_list_source",
                       parse_authors(["Chen R"])["source"], "list"))
    cases.append(_case("parse_authors_et_al_flag",
                       parse_authors("Wang H et al.")["et_al"], True))
    cases.append(_case("author_style_initials", author_style("Li M"),
                       "initials"))
    cases.append(_case("author_style_comma_initials",
                       author_style("Li, M."), "comma_initials"))
    cases.append(_case("author_style_cjk", author_style("张伟"), "cjk"))
    cases.append(_case("author_style_unknown", author_style("Zhang"),
                       "unknown"))
    cases.append(_case("author_summary_count",
                       author_summary(["Li M", "Zhao Q"])["count"], 2))

    # ---- 年份与页码 ----
    policy = Policy.from_dict(base["policy"])
    cases.append(_case("year_ok", year_diagnostics(2021, policy)["value"],
                       2021))
    cases.append(_case("year_future_code",
                       year_diagnostics(2031, policy)["codes"],
                       ["year_future"]))
    cases.append(_case("year_below_code",
                       year_diagnostics(1899, policy)["codes"],
                       ["year_below_range"]))
    cases.append(_case("year_string_parsed",
                       year_diagnostics("2021", policy)["value"], 2021))
    cases.append(_case("year_text_code",
                       year_diagnostics("in press", policy)["codes"],
                       ["year_type"]))
    cases.append(_case("year_missing_code",
                       year_diagnostics(None, policy)["codes"],
                       ["year_missing"]))
    cases.append(_case("pages_range_span", parse_pages("101-118")["span"],
                       18))
    cases.append(_case("pages_dash_low", parse_pages("55–70")["low"], 55))
    cases.append(_case("pages_single_span", parse_pages("77")["span"], 1))
    cases.append(_case("pages_order_code", parse_pages("118-101")["codes"],
                       ["page_order"]))
    cases.append(_case("pages_article_kind",
                       parse_pages("e12345")["kind"], "article_number"))
    cases.append(_case("field_order_ok",
                       check_field_order(["authors", "year", "title",
                                          "journal", "volume", "pages",
                                          "doi"])["ok"], True))
    cases.append(_case("field_order_violation",
                       check_field_order(["title", "year"])["ok"], False))

    # ---- IDF 与加权覆盖（已知参考值） ----
    idf = build_idf([["a", "b"], ["b"]])
    cases.append(_case("idf_document_total", idf["document_total"], 2))
    cases.append(_case("idf_default_value", idf["default_idf"], 2.098612))
    cases.append(_case("idf_rare_token", idf["table"]["a"], 1.405465))
    cases.append(_case("idf_common_token", idf["table"]["b"], 1.0))
    weighted = weighted_coverage(["a", "x"], ["a"], idf)
    cases.append(_case("weighted_coverage_ratio",
                       round(weighted["weighted_coverage"], 3), 0.401))
    cases.append(_case("weighted_coverage_unmatched",
                       weighted["unmatched_tokens"], ["x"]))

    # ---- 支持度四分支 + 断章取义 ----
    strong_claim = "一致性正则与伪标签筛选可以保持分割一致性"
    strong_evidence = base["references"][0]["abstract"]
    strong = score_support(strong_claim, strong_evidence, idf, policy)
    cases.append(_case("support_strong_verdict", strong.verdict,
                       SUPPORT_SUPPORTS))
    cases.append(_case("support_strong_above_threshold",
                       strong.score >= policy.support_threshold, True))
    weak_claim = "标注稀缺条件下，伪标签筛选的收益在跨中心比较中仍需报告。"
    weak_evidence = ("半监督分割引入一致性正则与伪标签筛选，"
                     "标注稀缺条件下保持分割一致性。")
    weak = score_support(weak_claim, weak_evidence, idf, policy)
    cases.append(_case("support_weak_verdict", weak.verdict, SUPPORT_WEAK))
    unsupported_claim = "量子芯片封装需要新型键合材料与低温工艺。"
    unsupported = score_support(unsupported_claim, weak_evidence, idf, policy)
    cases.append(_case("support_unsupported_verdict", unsupported.verdict,
                       SUPPORT_UNSUPPORTED))
    cases.append(_case("support_undetermined_claim",
                       score_support("", strong_evidence, idf,
                                     policy).verdict, SUPPORT_UNDETERMINED))
    cases.append(_case("support_undetermined_evidence",
                       score_support(strong_claim, "", idf,
                                     policy).verdict, SUPPORT_UNDETERMINED))
    conflict_claim = "伪标签数量增加后可以提升分割一致性。"
    conflict_evidence = "伪标签数量增加后，分割一致性下降，训练稳定性也下降。"
    conflict = score_support(conflict_claim, conflict_evidence, idf, policy)
    cases.append(_case("support_contradicts_verdict", conflict.verdict,
                       SUPPORT_CONTRADICTS))
    cases.append(_case("support_contradicts_flag", conflict.out_of_context,
                       True))
    cases.append(_case("support_contradicts_anchors_at_least_two",
                       len(conflict.anchors) >= 2, True))
    polarity_claim = "该方法在跨中心比较中不能保持分割一致性。"
    polarity_evidence = "该方法在跨中心比较中保持分割一致性。"
    polarity = score_support(polarity_claim, polarity_evidence, idf, policy)
    cases.append(_case("support_polarity_divergence",
                       polarity.polarity_divergence, True))
    cases.append(_case("support_polarity_caps_supports",
                       polarity.verdict in (SUPPORT_WEAK, SUPPORT_SUPPORTS),
                       True))
    cases.append(_case("support_score_repeatable",
                       score_support(strong_claim, strong_evidence, idf,
                                     policy).score, strong.score))
    cases.append(_case("aggregate_support_weakest",
                       aggregate_support([SUPPORT_SUPPORTS, SUPPORT_WEAK]),
                       SUPPORT_WEAK))
    cases.append(_case("aggregate_support_empty", aggregate_support([]),
                       SUPPORT_NOT_CITED))

    # ---- 数据模型往返 ----
    entry = ReferenceEntry(key="k1", authors=["Li M"], title="合成题录",
                           year_raw=2021, doi_raw="10.1000/k1",
                           journal="合成刊", volume="1", pages="1-9",
                           abstract="合成摘要", keywords=["合成"],
                           fields_order=["authors", "year"],
                           index=1)
    cases.append(_case("reference_roundtrip",
                       ReferenceEntry.from_dict(entry.to_dict()).to_dict(),
                       entry.to_dict()))
    context = CitationContext(citation_id="c01", key="k1",
                              sentence="合成句子 [k1]。", claim="合成声称",
                              section="引言", order=1)
    cases.append(_case("citation_roundtrip",
                       CitationContext.from_dict(
                           context.to_dict()).to_dict(),
                       context.to_dict()))
    cases.append(_case("citation_marker_present", context.marker_present(),
                       True))
    issue = _issue("I01", TARGET_REFERENCE, "k1", "doi", "doi_malformed",
                   "合成问题")
    cases.append(_case("issue_roundtrip",
                       FieldIssue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    revision = RevisionItem("V001", TARGET_REFERENCE, "k1",
                            "doi_malformed", SEVERITY_ERROR, "doi",
                            "合成说明", "合成动作")
    cases.append(_case("revision_roundtrip",
                       RevisionItem.from_dict(
                           revision.to_dict()).to_dict(),
                       revision.to_dict()))
    cases.append(_case("support_roundtrip",
                       SupportResult.from_dict(
                           strong.to_dict()).to_dict(), strong.to_dict()))
    existence = existence_from_issues(entry, policy, [issue])
    cases.append(_case("existence_roundtrip",
                       ExistenceResult.from_dict(
                           existence.to_dict()).to_dict(),
                       existence.to_dict()))
    cases.append(_case("policy_roundtrip",
                       Policy.from_dict(policy.to_dict()).to_dict(),
                       policy.to_dict()))
    cases.append(_case("parsed_roundtrip",
                       ParsedInput.from_dict(
                           parse_input(base).to_dict()).to_dict(),
                       parse_input(base).to_dict()))

    # ---- 解析与策略校验 ----
    cases.append(_case("parse_reference_count",
                       len(parse_input(base).references), 6))
    cases.append(_case("parse_citation_count",
                       len(parse_input(base).citations), 9))
    cases.append(_case("parse_policy_year_max",
                       parse_input(base).policy.year_max, 2026))
    cases.append(_raises(CitationSchemaError, parse_input, {"citations": []}))
    cases.append(_raises(CitationSchemaError, parse_input,
                         {"references": [], "citations": []}))
    no_claim = _clone(base)
    no_claim["citations"][0]["claim"] = ""
    cases.append(_raises(CitationSchemaError, parse_input, no_claim))
    duplicate_key = _clone(base)
    duplicate_key["references"][1]["key"] = duplicate_key["references"][0]["key"]
    cases.append(_raises(CitationSchemaError, parse_input, duplicate_key))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"weak_threshold": 0.7,
                          "support_threshold": 0.5}))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"year_min": 2030, "year_max": 2000}))
    cases.append(_raises(PolicyError, Policy.from_dict,
                         {"weight_weighted": 0.9, "weight_coverage": 0.3,
                          "weight_lcs": 0.2}))

    # ---- 正常分支：整包结论 ----
    cases.append(_case("bundle_reference_count",
                       len(banner.reference_checks), 6))
    cases.append(_case("bundle_citation_count",
                       len(banner.citation_checks), 9))
    cases.append(_case("bundle_all_existence_consistent",
                       all(item.existence.verdict == EXIST_LOCAL_CONSISTENT
                           for item in banner.reference_checks), True))
    cases.append(_case("bundle_all_supports",
                       all(item.support.verdict == SUPPORT_SUPPORTS
                           for item in banner.citation_checks), True))
    cases.append(_case("bundle_reference_support_all_supports",
                       all(item.support_verdict == SUPPORT_SUPPORTS
                           for item in banner.reference_checks), True))
    cases.append(_case("bundle_error_total", banner.stats["error_total"], 0))
    cases.append(_case("bundle_dangling_total",
                       banner.stats["dangling_total"], 0))
    cases.append(_case("bundle_uncited_total",
                       banner.stats["uncited_total"], 0))
    cases.append(_case("bundle_doi_valid_rate",
                       banner.stats["doi_valid_rate"], 1.0))
    cases.append(_case("bundle_support_classified_rate",
                       banner.stats["support_classified_rate"], 1.0))
    cases.append(_case("bundle_revision_codes",
                       sorted({item.issue_code for item in banner.revisions}),
                       ["author_style", "title_style",
                        "upstream_reference_missing", "volume_missing"]))
    cases.append(_case("bundle_no_network_issue_present",
                       "no_network_verification" in
                       {item.code for item in banner.issues}, True))
    cases.append(_case("bundle_constraints_all_ok",
                       all(row["ok"] for row in banner.constraint_rows), True))
    cases.append(_case("bundle_constraint_row_count",
                       len(banner.constraint_rows), 12))
    cases.append(_case("bundle_upstream_matched_keys",
                       banner.stats["upstream_missing_keys"], 6))
    cases.append(_case("bundle_stats_existence_sum",
                       sum(_as_mapping(
                           banner.stats["existence_counts"]).values()), 6))
    cases.append(_case("bundle_stats_support_sum",
                       sum(_as_mapping(
                           banner.stats["support_counts"]).values()), 9))
    cases.append(_case("bundle_status_sum",
                       banner.stats["error_total"]
                       + banner.stats["warning_total"]
                       + banner.stats["info_total"],
                       banner.stats["issue_total"]))

    # ---- 坏分支：悬空/未标记/未引用/重复 ----
    dangling = _clone(base)
    dangling["citations"].append({
        "citation_id": "c10", "key": "syn2099ghost", "section": "讨论",
        "sentence": "该结论见另一份材料 [syn2099ghost]。",
        "claim": "另一份材料给出的结论与此一致",
    })
    dangling_bundle = _bundle_from(dangling)
    cases.append(_case("dangling_detected",
                       "citation_dangling" in
                       {item.code for item in dangling_bundle.issues}, True))
    cases.append(_case("dangling_verdict_undetermined",
                       [item.support.verdict for item in
                        dangling_bundle.citation_checks
                        if item.key == "syn2099ghost"], [SUPPORT_UNDETERMINED]))
    cases.append(_case("dangling_has_existence_conclusion",
                       dangling_bundle.reference_by_key("syn2099ghost") is None,
                       True))

    unmarked = _clone(base)
    unmarked["citations"][0]["sentence"] = "该句没有标出引用键。"
    unmarked_bundle = _bundle_from(unmarked)
    cases.append(_case("marker_absent_detected",
                       "citation_marker_absent" in
                       {item.code for item in unmarked_bundle.issues}, True))

    uncited = _clone(base)
    uncited["citations"] = [item for item in uncited["citations"]
                            if item["key"] != "syn2020survey"]
    uncited_bundle = _bundle_from(uncited)
    cases.append(_case("uncited_detected", uncited_bundle.stats["uncited_total"],
                       1))
    cases.append(_case("uncited_reference_verdict",
                       uncited_bundle.reference_by_key(
                           "syn2020survey").support_verdict,
                       SUPPORT_NOT_CITED))

    duplicated = _clone(base)
    duplicated["citations"].append(_clone(duplicated["citations"][0]))
    duplicated["citations"][-1]["citation_id"] = "c11"
    duplicated_bundle = _bundle_from(duplicated)
    cases.append(_case("duplicate_citation_detected",
                       "citation_duplicate" in
                       {item.code for item in duplicated_bundle.issues}, True))

    # ---- 坏分支：不支持 / 断章取义 / 弱支持 ----
    unsupported_payload = _clone(base)
    unsupported_payload["citations"][0]["claim"] = \
        "量子芯片封装需要新型键合材料与低温工艺"
    unsupported_payload["citations"][0]["sentence"] = \
        "量子芯片封装需要新型键合材料与低温工艺 [syn2021seg]。"
    unsupported_bundle = _bundle_from(unsupported_payload)
    cases.append(_case("unsupported_branch_detected",
                       "citation_unsupported" in
                       {item.code for item in unsupported_bundle.issues}, True))
    cases.append(_case("unsupported_rate_positive",
                       unsupported_bundle.stats["unsupported_rate"] > 0, True))

    conflict_payload = _clone(base)
    conflict_payload["references"][0]["abstract"] = (
        "伪标签数量增加后，分割一致性下降，训练稳定性也下降。")
    conflict_payload["citations"][0]["claim"] = \
        "伪标签数量增加后可以提升分割一致性"
    conflict_payload["citations"][0]["sentence"] = \
        "伪标签数量增加后可以提升分割一致性 [syn2021seg]。"
    conflict_bundle = _bundle_from(conflict_payload)
    cases.append(_case("out_of_context_branch_detected",
                       "citation_out_of_context" in
                       {item.code for item in conflict_bundle.issues}, True))
    cases.append(_case("out_of_context_total",
                       conflict_bundle.stats["out_of_context_total"], 1))

    weak_payload = _clone(base)
    weak_payload["citations"][0]["claim"] = \
        "标注稀缺条件下，伪标签筛选的收益在跨中心比较中仍需报告"
    weak_payload["citations"][0]["sentence"] = \
        "标注稀缺条件下，伪标签筛选的收益在跨中心比较中仍需报告 [syn2021seg]。"
    weak_bundle = _bundle_from(weak_payload)
    cases.append(_case("weak_branch_detected",
                       "citation_weak" in
                       {item.code for item in weak_bundle.issues}, True))
    cases.append(_case("weak_reference_aggregate",
                       weak_bundle.reference_by_key(
                           "syn2021seg").support_verdict, SUPPORT_WEAK))

    # ---- 坏分支：题录字段 ----
    malformed = _clone(base)
    malformed["references"][0]["doi"] = "10.12/bad"
    malformed_bundle = _bundle_from(malformed)
    cases.append(_case("doi_malformed_branch",
                       malformed_bundle.reference_by_key(
                           "syn2021seg").existence.verdict,
                       EXIST_IDENTIFIER_MALFORMED))
    cases.append(_case("doi_malformed_issue_code",
                       "doi_malformed" in
                       {item.code for item in malformed_bundle.issues}, True))

    missing_doi = _clone(base)
    missing_doi["references"][0]["doi"] = ""
    missing_doi_bundle = _bundle_from(missing_doi)
    cases.append(_case("doi_absent_branch",
                       missing_doi_bundle.reference_by_key(
                           "syn2021seg").existence.verdict,
                       EXIST_IDENTIFIER_ABSENT))

    missing_author = _clone(base)
    missing_author["references"][1]["authors"] = []
    missing_author_bundle = _bundle_from(missing_author)
    cases.append(_case("incomplete_branch",
                       missing_author_bundle.reference_by_key(
                           "syn2022eval").existence.verdict,
                       EXIST_INCOMPLETE))

    duplicate_doi = _clone(base)
    duplicate_doi["references"][1]["doi"] = duplicate_doi["references"][0]["doi"]
    duplicate_doi_bundle = _bundle_from(duplicate_doi)
    cases.append(_case("record_conflict_branch",
                       duplicate_doi_bundle.reference_by_key(
                           "syn2022eval").existence.verdict,
                       EXIST_RECORD_CONFLICT))

    future_year = _clone(base)
    future_year["references"][0]["year"] = 2031
    future_year_bundle = _bundle_from(future_year)
    cases.append(_case("year_implausible_branch",
                       future_year_bundle.reference_by_key(
                           "syn2021seg").existence.verdict,
                       EXIST_YEAR_IMPLAUSIBLE))

    page_order = _clone(base)
    page_order["references"][0]["pages"] = "500-100"
    page_order_bundle = _bundle_from(page_order)
    cases.append(_case("page_order_branch",
                       "page_order" in
                       {item.code for item in page_order_bundle.issues}, True))

    field_order = _clone(base)
    field_order["references"][0]["fields_order"] = ["title", "year", "authors"]
    field_order_bundle = _bundle_from(field_order)
    cases.append(_case("field_order_branch",
                       "field_order_mismatch" in
                       {item.code for item in field_order_bundle.issues}, True))

    # ---- 渲染与复读 ----
    markdown = render_markdown(banner)
    cases.append(_case("markdown_has_scope_statement",
                       "未联网核验" in markdown, True))
    cases.append(_case("markdown_has_existence_section",
                       "## 2. 存在性核查（逐条）" in markdown, True))
    cases.append(_case("markdown_has_support_section",
                       "## 3. 支持度核查（每条正文引用）" in markdown, True))
    cases.append(_case("markdown_has_revision_section",
                       "## 5. 修订清单" in markdown, True))
    blocks = parse_markdown_blocks(markdown)
    cases.append(_case("markdown_existence_block_has_first_key",
                       "syn2021seg" in blocks["existence"], True))
    cases.append(_case("markdown_support_block_has_citation",
                       "c01" in blocks["support"], True))
    cases.append(_case("detail_rows_count", len(detail_rows(banner)), 9))
    cases.append(_case("reference_rows_count", len(reference_rows(banner)), 6))
    cases.append(_case("revision_rows_match",
                       len(revision_rows(banner)), len(banner.revisions)))
    cases.append(_case("issue_rows_sorted",
                       [SEVERITY_ORDER[item.severity]
                        for item in banner.issues]
                       == sorted(SEVERITY_ORDER[item.severity]
                                 for item in banner.issues), True))
    sample = [{"name": "a", "passed": True}, {"name": "b", "passed": False}]
    payload = render_self_test_payload(sample)
    cases.append(_case("self_test_payload_counts",
                       (payload["total"], payload["passed"], payload["failed"]),
                       (2, 1, 1)))

    # ---- 指纹与整包 ----
    repeat = _bundle_from(base, upstream=_upstream_state_available())
    cases.append(_case("fingerprint_reproducible", repeat.fingerprint,
                       banner.fingerprint))
    cases.append(_case("fingerprint_matches_payload",
                       sha256_obj(banner.fingerprint_payload),
                       banner.fingerprint))
    cases.append(_case("bundle_roundtrip",
                       AuditBundle.from_dict(banner.to_dict()).to_dict(),
                       banner.to_dict()))
    cases.append(_case("bundle_json_serializable",
                       isinstance(io.dumps_json(banner.to_dict()), str), True))
    cases.append(_case("verdict_from_codes_malformed",
                       verdict_from_codes(["doi_malformed"]),
                       EXIST_IDENTIFIER_MALFORMED))
    cases.append(_case("verdict_from_codes_clean",
                       verdict_from_codes(["volume_missing"]),
                       EXIST_LOCAL_CONSISTENT))
    cases.append(_case("recompute_constraint_ok",
                       recompute_constraint({"measured": 1.0, "lower": 1.0,
                                             "upper": 1.0}),
                       (True, "ok")))
    cases.append(_case("recompute_constraint_above",
                       recompute_constraint({"measured": 2.0, "lower": None,
                                             "upper": 1.0}),
                       (False, "above_upper")))
    return cases


# ---------------------------------------------------------------------------
# 17. 步骤类：装载 → 逐条核查 → 写产物 → 验收断言
# ---------------------------------------------------------------------------


class Step084(Step):
    SPEC_NUM = 84
    # 引用核查是程序化筛查：不代替作者与编辑确认文献主张，故不需人工审批闸门。
    requires_human = False
    description = ("逐条引用核查：DOI 格式与字段完整性、存在性（离线元数据口径）、"
                   "声称—证据支持度（覆盖/IDF 加权/LCS）、断章取义方向检查、"
                   "正文—题录一致性与修订清单；全程不联网")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.parsed: ParsedInput | None = None
        self.bundle: AuditBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.artifact_records: list[dict[str, Any]] = []

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_input(self.ctx)
        self.payload = payload
        parsed = parse_input(payload)
        self.parsed = parsed
        upstream = read_upstream(self.ctx)
        self.upstream = upstream
        self.bundle = build_audit(parsed, upstream, mode=self.ctx.mode,
                                  generated_at=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise AuditBuildError("核查结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []
        written.append(store.write_csv(ARTIFACT_DETAILS, detail_rows(bundle),
                                       DETAIL_FIELDS))
        written.append(store.write_csv(ARTIFACT_REVISIONS,
                                       revision_rows(bundle),
                                       REVISION_FIELDS))
        written.append(store.write_json(ARTIFACT_JSON,
                                        render_payload(bundle, self.ctx)))
        markdown = render_markdown(bundle, self.ctx)
        written.append(store.write_text(ARTIFACT_MD, markdown))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        recomputed = verify_artifacts(store, bundle)
        records: list[dict[str, Any]] = []
        for path in written:
            records.append({
                "path": path.name,
                "sha256": io.sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
        self.artifact_records = list(records)
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.ctx, records,
                                        recomputed)))

        stats = bundle.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "reference_total": stats["reference_total"],
                "citation_total": stats["citation_total"],
                "doi_valid_rate": stats["doi_valid_rate"],
                "existence_consistent_rate":
                    stats["existence_consistent_rate"],
                "support_classified_rate": stats["support_classified_rate"],
                "unsupported_rate": stats["unsupported_rate"],
                "out_of_context_total": stats["out_of_context_total"],
                "dangling_total": stats["dangling_total"],
                "uncited_total": stats["uncited_total"],
                "score_mean": stats["score_mean"],
                "score_min": stats["score_min"],
                "score_max": stats["score_max"],
                "issue_total": stats["issue_total"],
                "revision_total": stats["revision_total"],
                "error_total": stats["error_total"],
                "warning_total": stats["warning_total"],
                "info_total": stats["info_total"],
                "constraint_total": stats["constraint_total"],
                "constraint_failed": stats["constraint_failed"],
                "upstream_available": stats["upstream_available"],
                "upstream_missing_keys": stats["upstream_missing_keys"],
                "network_checked": False,
                "verification_scope": VERIFICATION_SCOPE,
                "fingerprint": bundle.fingerprint,
                "self_test_passed": sum(1 for case in self.selftest_results
                                        if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("逐条给出存在性（离线元数据口径）与支持度结论；"
                  "未联网核验，DOI 格式合法不等于文献存在；"
                  "修订清单由字段问题与不支持/弱支持/断章取义项推导"),
        )

    # ---------- 产物读取 ----------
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

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check("audit_built", False,
                          "核查结果未生成，无法核对产物", ARTIFACT_JSON)]
        state = self._read_json(ARTIFACT_JSON)
        markdown = self._read_text(ARTIFACT_MD)
        references = [_as_mapping(item) for item in
                      _as_sequence(state.get("references"))]
        citations = [_as_mapping(item) for item in
                     _as_sequence(state.get("citations"))]
        issues = [_as_mapping(item) for item in
                  _as_sequence(state.get("issues"))]
        revisions = [_as_mapping(item) for item in
                     _as_sequence(state.get("revision_list"))]
        stats = _as_mapping(state.get("stats"))
        scope = _as_mapping(state.get("scope"))
        try:
            policy = Policy.from_dict(state.get("policy") or {})
        except PolicyError:
            policy = Policy()
        idf_state = _as_mapping(state.get("idf"))
        checks: list[Check] = []

        # 1. 每条题录都有存在性结论 + 支持度结论（验收核心要求）
        reference_ok = bool(references) and all(
            _as_str(_as_mapping(item.get("existence")).get("verdict"))
            in EXISTENCE_VERDICTS
            and bool(_as_str(_as_mapping(item.get("existence")).get("statement")))
            and _as_str(item.get("support_verdict"))
            in REFERENCE_SUPPORT_VERDICTS
            and bool(_as_str(item.get("sha256_12")))
            for item in references)
        checks.append(Check(
            name="every_reference_has_both_conclusions",
            passed=(len(references) == len(bundle.reference_checks)
                    and reference_ok),
            detail=(f"题录 {len(references)} 条，均含存在性结论与非空说明、"
                    f"支持度结论={reference_ok}"),
            evidence=ARTIFACT_JSON))

        # 2. 每条正文引用都有支持度结论（含悬空引用的"无法判断"）
        citation_ok = all(
            _as_str(_as_mapping(item.get("support")).get("verdict"))
            in SUPPORT_VERDICTS
            and bool(_as_str(item.get("statement")))
            and bool(_as_str(item.get("citation_id")))
            for item in citations)
        checks.append(Check(
            name="every_citation_has_support_conclusion",
            passed=(len(citations) == len(bundle.citation_checks)
                    and citation_ok),
            detail=(f"正文引用 {len(citations)} 条，均含支持度结论与说明="
                    f"{citation_ok}"),
            evidence=ARTIFACT_DETAILS))

        # 3. 存在性结论可由产物里的问题代码逐条重算
        recomputed_existence = [
            {_as_str(item.get("key")): verdict_from_codes(
                [_as_str(code) for code in _as_sequence(
                    _as_mapping(item.get("existence")).get("codes"))])}
            for item in references]
        stored_existence = [
            {_as_str(item.get("key")): _as_str(
                _as_mapping(item.get("existence")).get("verdict"))}
            for item in references]
        checks.append(Check(
            name="existence_verdict_recomputable",
            passed=bool(references)
            and recomputed_existence == stored_existence,
            detail=(f"逐条重算存在性结论与记录一致="
                    f"{recomputed_existence == stored_existence}"
                    f"（{len(references)} 条）"),
            evidence=ARTIFACT_JSON))

        # 4. DOI 合规标记可由原始 DOI 字符串重算
        doi_flags = []
        for item in references:
            doi = _as_str(item.get("doi"))
            existence = _as_mapping(item.get("existence"))
            doi_flags.append({
                "key": _as_str(item.get("key")),
                "wellformed": validate_doi(doi) if doi else False,
                "present": bool(doi),
                "stored_wellformed": bool(existence.get("doi_wellformed")),
                "stored_present": bool(existence.get("doi_present")),
            })
        doi_ok = all(row["wellformed"] == row["stored_wellformed"]
                     and row["present"] == row["stored_present"]
                     for row in doi_flags)
        valid_count = sum(1 for row in doi_flags if row["wellformed"])
        checks.append(Check(
            name="doi_flags_recomputed",
            passed=bool(references) and doi_ok
            and valid_count == _as_int(stats.get("doi_valid_count"), -1),
            detail=(f"重算 DOI 合规 {valid_count} 条，记录 "
                    f"{stats.get('doi_valid_count')}，逐条一致={doi_ok}"),
            evidence=ARTIFACT_JSON))

        # 5. 支持度分数可由产物中的声称/证据文本与 IDF 表重算
        idf_payload = {"table": _as_mapping(idf_state.get("table")),
                       "default_idf": _as_float(idf_state.get("default_idf"),
                                                0.0)}
        recomputed_scores = 0
        mismatched: list[str] = []
        for item in citations:
            if not bool(item.get("resolved")):
                continue
            evidence = _as_str(item.get("evidence_text"))
            claim = _as_str(item.get("claim"))
            stored = _as_mapping(item.get("support"))
            result = score_support(claim, evidence, idf_payload, policy)
            recomputed_scores += 1
            if abs(result.score - _as_float(stored.get("score"), -1.0)) > 1e-9 \
                    or result.verdict != _as_str(stored.get("verdict")):
                mismatched.append(_as_str(item.get("citation_id")))
        checks.append(Check(
            name="support_scores_recomputed",
            passed=(recomputed_scores == sum(
                1 for item in citations if bool(item.get("resolved")))
                and not mismatched),
            detail=(f"重算 {recomputed_scores} 条已解析引用的支持度，"
                    f"不一致 {mismatched or '无'}"),
            evidence=ARTIFACT_JSON))

        # 6. 修订清单覆盖全部应修订问题（口径说明项除外），顺序与严重度一致
        expected_pairs = [
            (_as_str(item.get("target_key")), _as_str(item.get("code")),
             _as_str(item.get("severity")))
            for item in issues
            if _as_str(item.get("code")) not in REVISION_EXCLUDED_CODES]
        actual_pairs = [
            (_as_str(item.get("target_key")), _as_str(item.get("issue_code")),
             _as_str(item.get("severity")))
            for item in revisions]
        checks.append(Check(
            name="revision_list_covers_issues",
            passed=(expected_pairs == actual_pairs and bool(revisions)),
            detail=(f"问题 {len(expected_pairs)} 项需修订，清单 "
                    f"{len(actual_pairs)} 项，逐项一致="
                    f"{expected_pairs == actual_pairs}"),
            evidence=ARTIFACT_REVISIONS))

        # 7. 修订清单 CSV 与 JSON 逐项一致（ID 与代码可比）
        try:
            revision_csv = io.read_csv(self.store.resolve(ARTIFACT_REVISIONS))
        except (FileNotFoundError, OSError, ValueError):
            revision_csv = []
        csv_ids = [_as_str(row.get("revision_id")) for row in revision_csv]
        json_ids = [_as_str(item.get("revision_id")) for item in revisions]
        csv_codes = [_as_str(row.get("issue_code")) for row in revision_csv]
        json_codes = [_as_str(item.get("issue_code")) for item in revisions]
        checks.append(Check(
            name="revision_csv_matches_json",
            passed=(bool(revision_csv) and csv_ids == json_ids
                    and csv_codes == json_codes),
            detail=(f"CSV {len(revision_csv)} 行 / JSON {len(revisions)} 项，"
                    f"ID 与代码逐行一致={csv_ids == json_ids and csv_codes == json_codes}"),
            evidence=ARTIFACT_REVISIONS))

        # 8. 逐条引用明细 CSV 与结论一致（ID/判定/句子哈希）
        try:
            detail_csv = io.read_csv(self.store.resolve(ARTIFACT_DETAILS))
        except (FileNotFoundError, OSError, ValueError):
            detail_csv = []
        detail_ok = len(detail_csv) == len(citations) and all(
            _as_str(row.get("citation_id")) == _as_str(item.get("citation_id"))
            and _as_str(row.get("support_verdict"))
            == _as_str(_as_mapping(item.get("support")).get("verdict"))
            and _as_str(row.get("sentence_sha256_12"))
            == _as_str(item.get("sentence_sha256_12"))
            for row, item in zip(detail_csv, citations))
        checks.append(Check(
            name="detail_csv_matches_citations",
            passed=bool(detail_csv) and detail_ok,
            detail=(f"明细 CSV {len(detail_csv)} 行 / 引用 {len(citations)} 条；"
                    f"逐行一致={detail_ok}"),
            evidence=ARTIFACT_DETAILS))

        # 9. 统计口径自洽：分项计数之和等于总数，严重度之和等于问题总数
        existence_sum = sum(_as_int(value, 0) for value in
                            _as_mapping(stats.get("existence_counts")).values())
        support_sum = sum(_as_int(value, 0) for value in
                          _as_mapping(stats.get("support_counts")).values())
        severity_sum = (_as_int(stats.get("error_total"), -1)
                        + _as_int(stats.get("warning_total"), -1)
                        + _as_int(stats.get("info_total"), -1))
        checks.append(Check(
            name="stats_consistent",
            passed=(existence_sum == len(references)
                    and support_sum == len(citations)
                    and severity_sum == len(issues)
                    and _as_int(stats.get("issue_total"), -1) == len(issues)
                    and _as_int(stats.get("revision_total"), -1)
                    == len(revisions)),
            detail=(f"存在性分项和 {existence_sum}/{len(references)}，"
                    f"支持度分项和 {support_sum}/{len(citations)}，"
                    f"严重度和 {severity_sum}/{len(issues)}"),
            evidence=ARTIFACT_JSON))

        # 10. 约束实测表可逐行复算且本次全部通过
        constraint_rows = [_as_mapping(item) for item in
                           _as_sequence(state.get("constraint_rows"))]
        row_names = {_as_str(row.get("constraint")) for row in constraint_rows}
        required = {"reference_total", "doi_valid_rate",
                    "existence_consistent_rate", "support_classified_rate",
                    "unsupported_rate", "out_of_context_total",
                    "dangling_total", "uncited_total", "error_issue_total"}
        rows_consistent = all(
            recompute_constraint(row) == (bool(row.get("ok")),
                                          _as_str(row.get("status")))
            for row in constraint_rows)
        checks.append(Check(
            name="constraint_table_recomputable",
            passed=(len(constraint_rows) >= 10 and required <= row_names
                    and rows_consistent
                    and all(bool(row.get("ok")) for row in constraint_rows)
                    and _as_int(stats.get("constraint_failed"), -1) == 0),
            detail=(f"约束 {len(constraint_rows)} 行，必备项齐备="
                    f"{required <= row_names}，逐行可复算={rows_consistent}，"
                    f"未通过 {_as_int(stats.get('constraint_failed'), -1)} 项"),
            evidence=ARTIFACT_JSON))

        # 11. 指纹可由 JSON 内的载荷重算
        fingerprint_payload = state.get("fingerprint_payload")
        recomputed_fingerprint = sha256_obj(fingerprint_payload) \
            if fingerprint_payload else ""
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed_fingerprint)
                    and recomputed_fingerprint
                    == _as_str(state.get("fingerprint"))
                    == bundle.fingerprint),
            detail=(f"重算 {recomputed_fingerprint[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…"),
            evidence=ARTIFACT_JSON))

        # 12. 报告确实给出逐条结论，且口径声明出现在正文
        blocks = parse_markdown_blocks(markdown)
        keys_in_report = [item for item in references
                          if _as_str(item.get("key")) in blocks["existence"]]
        checks.append(Check(
            name="report_states_conclusions_and_scope",
            passed=(bool(blocks["existence"]) and bool(blocks["support"])
                    and len(keys_in_report) == len(references)
                    and "未联网核验" in markdown
                    and f"共 {len(revisions)} 项" in markdown),
            detail=(f"存在性段落含 {len(keys_in_report)}/{len(references)} 个键，"
                    f"支持度段落非空={bool(blocks['support'])}，"
                    f"报告含未联网声明={'未联网核验' in markdown}"),
            evidence=ARTIFACT_MD))

        # 13. 口径字段固定为"未联网核验"，且不出现相反声明
        checks.append(Check(
            name="network_scope_declared",
            passed=(_as_str(scope.get("verification_scope"))
                    == VERIFICATION_SCOPE
                    and scope.get("network_checked") is False
                    and stats.get("network_checked") is False),
            detail=(f"scope={_as_str(scope.get('verification_scope'))}，"
                    f"network_checked={scope.get('network_checked')}"),
            evidence=ARTIFACT_JSON))

        # 14. 悬空引用必须有明确原因（不能只标"不支持"而说不清对象）
        reference_keys = {_as_str(item.get("key")) for item in references}
        dangling_ok = all(
            (bool(item.get("resolved")) == (
                _as_str(item.get("key")) in reference_keys))
            and (bool(item.get("resolved"))
                 or "citation_dangling" in
                 {_as_str(code) for code in _as_sequence(
                     item.get("issue_codes"))})
            for item in citations)
        checks.append(Check(
            name="citation_resolution_consistent",
            passed=bool(citations) and dangling_ok,
            detail=(f"{len(citations)} 条引用与题录键集合一致，"
                    f"悬空项均标注 citation_dangling={dangling_ok}"),
            evidence=ARTIFACT_JSON))

        # 15. 上游记录与实际文件一致（可用则核对 SHA 与计数，不可用则核对原因）
        upstream = _as_mapping(state.get("upstream"))
        upstream_state = _as_mapping(upstream.get("state"))
        comparison = _as_mapping(upstream.get("comparison"))
        if upstream_state.get("available"):
            path = PROJECT_ROOT / _as_str(upstream_state.get("path"))
            try:
                actual_sha = io.sha256_file(path) if path.is_file() else ""
            except OSError:
                actual_sha = ""
            upstream_ok = (bool(actual_sha)
                           and actual_sha == _as_str(upstream_state.get("sha256"))
                           and _as_int(upstream_state.get("rows"), -1) > 0
                           and len(_as_sequence(comparison.get("matched_keys")))
                           + len(_as_sequence(
                               comparison.get("missing_in_upstream")))
                           == len(references))
            upstream_detail = (f"上游 {_as_str(upstream_state.get('path'))} "
                               f"SHA 一致={actual_sha == _as_str(upstream_state.get('sha256'))}，"
                               f"键匹配 "
                               f"{len(_as_sequence(comparison.get('matched_keys')))}")
        else:
            upstream_ok = (bool(_as_str(upstream_state.get("reason")))
                           and not _as_sequence(comparison.get("matched_keys")))
            upstream_detail = (
                f"上游不可用，原因：{_as_str(upstream_state.get('reason'))}")
        checks.append(Check(
            name="upstream_record_consistent",
            passed=upstream_ok,
            detail=upstream_detail,
            evidence=ARTIFACT_JSON))

        # 16. 自检模式必须在报告中声明合成材料，真实模式不得出现该声明
        mode = _as_str(state.get("mode")) or self.ctx.mode
        notice_present = SELFTEST_NOTICE in markdown
        checks.append(Check(
            name="mode_notice_consistent",
            passed=(notice_present if mode == "selftest"
                    else not notice_present),
            detail=(f"模式 {mode}，合成声明="
                    f"{'存在' if notice_present else '不存在'}"),
            evidence=ARTIFACT_MD))

        # 17. 内嵌自测规模与结果
        passed_cases = sum(1 for case in self.selftest_results
                           if case.get("passed"))
        checks.append(Check(
            name="module_self_test_sufficient",
            passed=(len(self.selftest_results) >= 40
                    and passed_cases == len(self.selftest_results)
                    and self.store.exists(ARTIFACT_SELFTEST)),
            detail=(f"内嵌自测 {passed_cases}/{len(self.selftest_results)} 通过，"
                    "要求 >= 40 且全过"),
            evidence=ARTIFACT_SELFTEST))
        return checks


STEP_CLASS = Step084


# ---------------------------------------------------------------------------
# 18. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 084 citation_verification：逐条引用真实性与支持度核查")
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


if __name__ == "__main__":
    _sys.exit(main())
