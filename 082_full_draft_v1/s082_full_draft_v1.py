# -*- coding: utf-8 -*-
"""步骤 082/100 · full_draft_v1（整合章节，统一术语/符号/图表编号）。

规格唯一来源：项目根 ``steps_data.py`` 的 num=82 记录，本模块不另写一套规格。
    职责  : 整合章节，统一术语/符号/图表编号
    输入  : 067/076/077 + 081 模板（可选上游，缺失如实记为不可用）
    输出  : 全文初稿
    产物  : outputs/082_draft_v1.pdf（真实 PDF 1.4）+ 同名 .md 全文
    验收  : 术语表一致；图表编号连续；引用键全部解析
    关联  : researchkit H4「编号连续性检查」

本模块把"全文整合"翻译成一组**可复算的结构一致性计算**，而不是让程序写论文：

    1. 术语统一：输入给出术语表（规范形 + 变体 + 定义 + 使用范围）。程序构建
       变体→规范形索引，检测"同一变体指向多个规范形"的冲突；对变体链做传递
       闭包（A→B, B→C 得到 A→C）并检测环；再按**最长优先、单遍替换**的正则
       把各章节正文里的变体改写为规范形，避免"替换产物被再次替换"的级联错误。
       替换后把规范形跨度遮蔽（mask）再检索变体，得到真实的**残留变体**清单。
    2. 符号表：每个符号给出含义/单位/适用范围；程序按字符边界（ASCII 符号要求
       前后不是标识符字符，希腊字母/中文符号按字面）统计各章节出现次数，
       找出"有定义未使用""使用未定义""同符号两义"三类问题。
    3. 图表编号：正文中按**阅读顺序**抽取图/表引用（Fig./Figure/图、Tab./Table/表），
       首次出现顺序决定统一编号 1..N；再与声明编号比对，得到缺号（gap）、重号、
       悬空引用（引用了不存在的编号）、未被引用项；最后把正文里的旧编号改写为
       统一前缀 + 新编号。
    4. 引用键解析：从方括号引用组（``[@a2020; @b2021]`` / ``[a2020, b2021]``）与
       正文裸键中抽取引用键，按首次出现顺序编号 1..M，与参考文献表逐键比对，
       得到未解析键、未被引用的参考文献、重复键、DOI 形态异常；正文改写为数值
       引用 ``[k]``，参考文献按引用顺序重排。
    5. 一致性问题清单：上述四层计算出的问题统一成 ``Issue`` 记录（code / severity /
       subject / detail / evidence），按严重度与位置确定性排序，落成 CSV 与 JSON。
    6. 全文装配：章节正文（已统一术语/符号表述/编号/引用）+ 术语表 + 符号表 +
       图清单 + 表清单 + 参考文献 + 问题清单 + 数据血缘，装配为中文 Markdown 全文；
       同时用**纯标准库**写成合法 PDF 1.4（Catalog/Pages/Page/Contents/Font、
       正确字节偏移 xref、trailer、%%EOF），非 ASCII 字符做可逆 ``[U+XXXX]``
       转写，完整中文在 .md 中。

产物（全部由结构化结果驱动，程序不新增研究句子）：
    * ``082_draft_v1.pdf``：真实 PDF 1.4 全文（ASCII 转写）；
    * ``082_draft_v1.md``：中文全文（章节 + 表 + 清单 + 参考文献）；
    * ``082_integration.json``：完整结构化整合结果（含术语解析、编号映射、
      引用编号、问题清单、统计、指纹）；
    * ``082_issues.csv``：一致性问题清单；
    * ``082_term_conflicts.csv``：术语冲突/残留/近似变体表；
    * ``082_symbols.csv``：符号使用统计；
    * ``082_numbering.csv``：图/表编号映射与连续性明细；
    * ``082_references.csv``：参考文献解析与编号；
    * ``082_pdf_layout.json``：PDF 字节布局（对象偏移、xref 偏移、校验结果）；
    * ``082_self_test.json`` / ``082_verification.json``：自测与核验记录。

它明确不做、也绝不伪装做的事：
    * 不替作者写研究内容：章节标题与正文必须来自输入，缺输入由框架抛
      ``EvidenceError`` 阻塞，程序不生成任何替代文本；
    * 不伪造 PDF：不用"改扩展名的文本"冒充，字节结构由 ``validate_pdf_bytes``
      逐项核对（头、xref 偏移与对象实际位置一致、/Size、页数、%%EOF）；
    * 不把"编号已重排"谎称为"内容已审校"：术语残留、缺号、未解析键都会
      如实写入问题清单，并在验收断言中按严重度门禁；
    * 不联网、不臆造上游：67/76/77/81 产物只做可选读取，缺失记录为不可用；
    * 不读取编号不小于本步的产物，也不写别的步骤目录。

模块自包含：除 research_agent 框架外仅依赖标准库，可独立单跑：
    python 082_full_draft_v1/s082_full_draft_v1.py --self-test
    python 082_full_draft_v1/s082_full_draft_v1.py --selftest
    python -m research_agent run 082 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（082_full_draft_v1/），不是 Python 包。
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

STEP_NUM = 82
SLUG = "full_draft_v1"

INPUT_NAME = "082_input"

# 主产物名严格取自规格，保证代码与 steps_data.py 同源。
ARTIFACT_PDF = spec_of(STEP_NUM).artifact_rel          # 082_draft_v1.pdf
ARTIFACT_MD = "082_draft_v1.md"                        # 同名中文全文
ARTIFACT_STATE = "082_integration.json"                # 结构化整合结果
ARTIFACT_ISSUES = "082_issues.csv"                     # 一致性问题清单
ARTIFACT_TERMS = "082_term_conflicts.csv"              # 术语冲突/残留表
ARTIFACT_SYMBOLS = "082_symbols.csv"                   # 符号使用统计
ARTIFACT_NUMBERING = "082_numbering.csv"               # 图表编号映射
ARTIFACT_REFS = "082_references.csv"                   # 参考文献解析
ARTIFACT_LAYOUT = "082_pdf_layout.json"                # PDF 字节布局
ARTIFACT_SELFTEST = "082_self_test.json"               # 内嵌自测记录
ARTIFACT_VERIFICATION = "082_verification.json"        # 校验记录

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 上游：本步规格声明读取 067/076/077 + 081，全部为可选（缺失不算失败）。
UPSTREAM_STEPS: tuple[tuple[int, str], ...] = (
    (67, "results_chapter"),
    (76, "discussion_chapter"),
    (77, "limitations_section"),
    (81, "venue_template"),
)

# 受控枚举：问题严重度与问题代码。
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"
SEVERITY_ORDER = {SEVERITY_ERROR: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}
SEVERITY_SET = frozenset(SEVERITY_ORDER)

ISSUE_CODES = (
    "term_variant_multi_canonical",
    "term_chain_cycle",
    "term_residual_variant",
    "term_near_variant_candidate",
    "symbol_duplicate_definition",
    "symbol_used_undefined",
    "symbol_defined_unused",
    "figure_declaration_unparsable",
    "figure_duplicate_number",
    "figure_number_gap",
    "figure_reference_unresolved",
    "figure_unreferenced",
    "figure_id_number_mismatch",
    "figure_order_differs",
    "table_declaration_unparsable",
    "table_duplicate_number",
    "table_number_gap",
    "table_reference_unresolved",
    "table_unreferenced",
    "table_id_number_mismatch",
    "table_order_differs",
    "citation_key_unresolved",
    "citation_reference_duplicate",
    "citation_reference_dangling",
    "citation_doi_malformed",
    "citation_declared_key_unresolved",
    "upstream_unavailable",
    "upstream_term_drift",
)

# 图/表引用与声明标签的识别正则（同时接受英文与中文写法）。
FIGURE_REF_PATTERN = re.compile(
    r"(?:Fig(?:ure)?\.?|图)\s*0*(\d{1,3})(?!\d)", re.IGNORECASE)
TABLE_REF_PATTERN = re.compile(
    r"(?:Tab(?:le)?\.?|表)\s*0*(\d{1,3})(?!\d)", re.IGNORECASE)

# 引用：方括号组、键形态、裸键边界。
BRACKET_GROUP_PATTERN = re.compile(r"\[([^\[\]\n]{0,200})\]")
CITATION_SPLIT_PATTERN = re.compile(r"[;,]")
KEY_SHAPE_PATTERN = re.compile(r"^@?[A-Za-z][A-Za-z0-9_:.\-]{1,60}$")
KEY_DIGIT_PATTERN = re.compile(r"[0-9]")
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$")

# 文本切分：CJK 连续块、拉丁标识符、希腊字母、unicode 转写标记。
CJK_RUN_PATTERN = re.compile(r"[\u3400-\u9fff]{2,}")
LATIN_TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,}")
GREEK_SYMBOL_PATTERN = re.compile(r"[\u0370-\u03FF]")
UNICODE_TAG_PATTERN = re.compile(r"\[U\+([0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})\]")
WHITESPACE_PATTERN = re.compile(r"\s+")

# 术语遮蔽用的私有区哨兵：既不是拉丁字符也不是 CJK，不会误命中变体。
MASK_SENTINEL = "\uE000"

# PDF 1.4 版式参数（可被 ctx.config_value 覆盖）。
PDF_PAGE_WIDTH = 612
PDF_PAGE_HEIGHT = 792
PDF_FONT_SIZE = 10
PDF_LEADING = 13
PDF_MARGIN = 50
PDF_LINE_WIDTH = 92
PDF_LINES_PER_PAGE = 56
PDF_HEADER = b"%PDF-1.4\n"
PDF_COMMENT = (b"% pure-stdlib pdf-1.4; ascii-transliterated body; "
               b"full chinese text in companion .md\n")
PDF_FONT_BODY = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                 b"/Encoding /WinAnsiEncoding >>")
PDF_CATALOG_BODY = b"<< /Type /Catalog /Pages 2 0 R >>"

# PDF 结构解析正则（字节级）。
STARTXREF_PATTERN = re.compile(rb"startxref\s+(\d+)\s+%%EOF")
SIZE_PATTERN = re.compile(rb"/Size\s+(\d+)")
COUNT_PATTERN = re.compile(rb"/Count\s+(\d+)")
PAGE_OBJ_PATTERN = re.compile(rb"/Type\s*/Page(?!s)")
TJ_PATTERN = re.compile(rb"\(((?:\\.|[^\\()])*)\)\s*Tj")

# 术语近似变体的默认判定阈值（相似度），可被输入 thresholds 覆盖。
DEFAULT_NEAR_VARIANT_SIMILARITY = 0.75
DEFAULT_NEAR_VARIANT_LIMIT = 24
MIN_SECTION_BODY_CHARS = 2
MAX_VARIANT_CHAIN = 64

# 主文档章节标题（验收时逐条核对，顺序即正文顺序）。
DOC_SECTIONS: tuple[str, ...] = (
    "整合口径与数据来源",
    "术语表（统一后）",
    "符号表",
    "正文（整合稿）",
    "图清单",
    "表清单",
    "参考文献（按引用顺序）",
    "一致性问题清单",
    "上游来源可用性",
    "复核与复现",
)

ISSUE_FIELDS = ("severity", "code", "subject", "detail", "evidence")
TERM_FIELDS = ("canonical", "kind", "surface", "detail", "severity")
SYMBOL_FIELDS = ("symbol", "meaning", "unit", "scope", "occurrences",
                 "section_count", "defined", "used")
NUMBERING_FIELDS = ("kind", "source_id", "declared_number", "text_position",
                    "unified_number", "unified_label", "referenced",
                    "caption")
REFERENCE_FIELDS = ("number", "key", "cited", "title", "doi", "year",
                    "doi_wellformed")


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class DraftSchemaError(ValueError):
    """稿件结构（章节/图表/参考文献）不符合 schema。"""


class TermTableError(ValueError):
    """术语表本身不可用（空规范形、重复规范形等）。"""


class SymbolTableError(ValueError):
    """符号表不可用（空符号、空含义等）。"""


class NumberingError(ValueError):
    """图表编号无法从标签解析。"""


class CitationResolutionError(ValueError):
    """引用键形态非法或参考文献表结构损坏。"""


class PDFBuildError(RuntimeError):
    """PDF 装配参数非法（空正文、非法版式）。"""


# ---------------------------------------------------------------------------
# 2. 文本与数值工具（全部本文件内联实现）
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
    """把任意值转成字符串，None 记为占位空串而不是 "None"。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _as_str_list(raw: Any, *, split_commas: bool = False) -> list[str]:
    """把标量/序列统一成去空白的字符串列表。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = raw.split(",") if split_commas else [raw]
    elif isinstance(raw, (list, tuple, set)):
        parts = [_as_str(item) for item in raw]
    else:
        parts = [_as_str(raw)]
    out: list[str] = []
    for part in parts:
        text = part.strip()
        if text:
            out.append(text)
    return out


def _as_int_or_none(raw: Any) -> int | None:
    """宽松整数解析：只接受纯数字字符串或整数，其它一律 None（不猜）。"""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    text = _as_str(raw).strip()
    if not text:
        return None
    if text.lstrip("+-").isdigit():
        try:
            return int(text)
        except ValueError:
            return None
    return None


def _as_float(raw: Any, default: float) -> float:
    """宽松浮点解析，失败时返回默认值（只用于阈值配置）。"""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    if value != value or value in (float("inf"), float("-inf")):
        return default
    return value


def _as_mapping(raw: Any) -> dict[str, Any]:
    """仅当 raw 是 Mapping 时返回浅拷贝字典，否则空字典。"""
    if isinstance(raw, Mapping):
        return {str(k): v for k, v in raw.items()}
    return {}


def _require_sequence(raw: Any, *, where: str) -> list[Any]:
    """要求非空列表；否则抛 DraftSchemaError 并指出位置。"""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise DraftSchemaError(f"{where} 必须是非空列表，收到 {type(raw).__name__}")
    return list(raw)


def normalize_space(text: Any) -> str:
    """把连续空白折叠为单个空格并去掉首尾空白。"""
    return WHITESPACE_PATTERN.sub(" ", _as_str(text)).strip()


def fold_unicode(text: Any) -> str:
    """NFKC 归一：全角转半角、兼容字符折叠，用于等价判定而非展示。"""
    return unicodedata.normalize("NFKC", _as_str(text))


def normalize_key(text: Any) -> str:
    """引用键归一：折叠全角、去 ``@``、去首尾空白，保留大小写（键区分大小写）。"""
    folded = fold_unicode(text).strip()
    if folded.startswith("@"):
        folded = folded[1:]
    return folded


def sha256_text(text: Any) -> str:
    """文本的 SHA-256（UTF-8 编码），用于指纹与溯源。"""
    return hashlib.sha256(_as_str(text).encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    """确定性 JSON 序列化：排序键、紧凑分隔、非 ASCII 保留。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def sha256_obj(obj: Any) -> str:
    """对象规范序列化后的 SHA-256。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def levenshtein(left: str, right: str) -> int:
    """经典编辑距离（插入/删除/替换各计 1），滚动数组实现。"""
    a = fold_unicode(left)
    b = fold_unicode(right)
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
            current.append(min(current[j - 1] + 1,
                               previous[j] + 1,
                               previous[j - 1] + (0 if ca == cb else 1)))
        previous = current
    return previous[-1]


def normalized_similarity(left: Any, right: Any) -> float:
    """1 - 编辑距离/较长串长度；两者皆空时定义为 1.0。"""
    a, b = fold_unicode(left), fold_unicode(right)
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


def mean_of(values: Sequence[float]) -> float:
    """算术均值；空序列返回 0.0（由调用方判断是否可比）。"""
    if not values:
        return 0.0
    total = 0.0
    for value in values:
        total += float(value)
    return total / len(values)


def round12(value: float) -> float:
    """统一保留 12 位小数，避免浮点尾差写进产物导致重算不等。"""
    return float(f"{float(value):.12f}")


def dense_numbers(numbers: Iterable[int]) -> bool:
    """一组编号是否恰好是 1..N 的一个排列（连续、无重、无缺）。"""
    values = sorted(int(n) for n in numbers)
    if not values:
        return False
    return values == list(range(1, len(values) + 1))


def count_occurrences(text: Any, needle: str) -> int:
    """字面子串出现次数；空 needle 定义 0（避免无限计数）。"""
    haystack = _as_str(text)
    if not needle:
        return 0
    return haystack.count(needle)


# ---------------------------------------------------------------------------
# 3. 数据模型（每个都有 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Section:
    """一个章节：id / 标题 / 正文 / 顺序 / 来源标记。"""

    id: str = ""
    title: str = ""
    body: str = ""
    order: int = 0
    source: str = "input"

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "body": self.body,
                "order": self.order, "source": self.source}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Section":
        return cls(
            id=_as_str(payload.get("id")).strip(),
            title=_as_str(payload.get("title")).strip(),
            body=_as_str(payload.get("body")),
            order=_as_int_or_none(payload.get("order")) or 0,
            source=_as_str(payload.get("source")) or "input",
        )


@dataclass
class TermEntry:
    """术语表条目：规范形 + 变体 + 定义 + 适用范围。"""

    canonical: str = ""
    variants: list[str] = field(default_factory=list)
    definition: str = ""
    scope: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"canonical": self.canonical,
                "variants": list(self.variants),
                "definition": self.definition,
                "scope": list(self.scope)}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TermEntry":
        return cls(
            canonical=_as_str(payload.get("canonical")).strip(),
            variants=_as_str_list(payload.get("variants"), split_commas=False),
            definition=_as_str(payload.get("definition")).strip(),
            scope=_as_str_list(payload.get("scope"), split_commas=True),
        )

    def surface_forms(self) -> list[str]:
        """规范形 + 全部变体（去重、去空），用于遮蔽与近似检测。"""
        forms: list[str] = []
        for form in [self.canonical] + list(self.variants):
            text = form.strip()
            if text and text not in forms:
                forms.append(text)
        return forms


@dataclass
class SymbolEntry:
    """符号表条目：符号 / 含义 / 单位 / 适用范围。"""

    symbol: str = ""
    meaning: str = ""
    unit: str = ""
    scope: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"symbol": self.symbol, "meaning": self.meaning,
                "unit": self.unit, "scope": self.scope}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SymbolEntry":
        return cls(
            symbol=_as_str(payload.get("symbol")).strip(),
            meaning=_as_str(payload.get("meaning")).strip(),
            unit=_as_str(payload.get("unit")).strip(),
            scope=_as_str(payload.get("scope")).strip(),
        )


@dataclass
class FigureItem:
    """图声明：id（如 Fig1）/ 题注 / 所属章节 / 声明编号。"""

    id: str = ""
    caption: str = ""
    section_id: str = ""
    declared_number: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "caption": self.caption,
                "section_id": self.section_id,
                "declared_number": self.declared_number}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FigureItem":
        return cls(
            id=_as_str(payload.get("id")).strip(),
            caption=_as_str(payload.get("caption")).strip(),
            section_id=_as_str(payload.get("section_id")).strip(),
            declared_number=_as_int_or_none(payload.get("declared_number")),
        )


@dataclass
class TableItem:
    """表声明：id / 题注 / 所属章节 / 声明编号 / 表头 / 数据行。"""

    id: str = ""
    caption: str = ""
    section_id: str = ""
    declared_number: int | None = None
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "caption": self.caption,
                "section_id": self.section_id,
                "declared_number": self.declared_number,
                "headers": list(self.headers),
                "rows": [list(row) for row in self.rows]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TableItem":
        raw_rows = payload.get("rows") or []
        rows: list[list[str]] = []
        if isinstance(raw_rows, (list, tuple)):
            for row in raw_rows:
                if isinstance(row, (list, tuple)):
                    rows.append([_as_str(cell) for cell in row])
                else:
                    rows.append([_as_str(row)])
        return cls(
            id=_as_str(payload.get("id")).strip(),
            caption=_as_str(payload.get("caption")).strip(),
            section_id=_as_str(payload.get("section_id")).strip(),
            declared_number=_as_int_or_none(payload.get("declared_number")),
            headers=_as_str_list(payload.get("headers")),
            rows=rows,
        )


@dataclass
class ReferenceEntry:
    """参考文献条目：键 / 题名 / DOI / 年份 / 作者。"""

    key: str = ""
    title: str = ""
    doi: str = ""
    year: int | None = None
    authors: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "title": self.title, "doi": self.doi,
                "year": self.year, "authors": self.authors}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReferenceEntry":
        return cls(
            key=normalize_key(payload.get("key")),
            title=_as_str(payload.get("title")).strip(),
            doi=_as_str(payload.get("doi")).strip(),
            year=_as_int_or_none(payload.get("year")),
            authors=_as_str(payload.get("authors")).strip(),
        )


@dataclass
class Issue:
    """一致性/结构问题记录。severity 属于受控枚举，code 属于问题代码集合。"""

    code: str = ""
    severity: str = SEVERITY_INFO
    subject: str = ""
    detail: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "severity": self.severity,
                "subject": self.subject, "detail": self.detail,
                "evidence": self.evidence}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Issue":
        severity = _as_str(payload.get("severity")).strip()
        if severity not in SEVERITY_SET:
            severity = SEVERITY_INFO
        return cls(
            code=_as_str(payload.get("code")).strip(),
            severity=severity,
            subject=_as_str(payload.get("subject")).strip(),
            detail=_as_str(payload.get("detail")).strip(),
            evidence=_as_str(payload.get("evidence")).strip(),
        )

    def sort_key(self) -> tuple[int, str, str, str]:
        """严重度 → 代码 → 主题 → 明细，保证清单顺序完全确定。"""
        return (SEVERITY_ORDER.get(self.severity, 9), self.code,
                self.subject, self.detail)


@dataclass
class NumberingResult:
    """图/表编号计算结果：声明序列、正文首现序列、映射、缺陷集合。"""

    kind: str = "figure"
    prefix: str = "Figure"
    declared: list[int] = field(default_factory=list)
    text_order: list[int] = field(default_factory=list)
    mapping: dict[str, int] = field(default_factory=dict)
    duplicates: list[int] = field(default_factory=list)
    gaps: list[int] = field(default_factory=list)
    unresolved: list[int] = field(default_factory=list)
    unreferenced: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    id_number_mismatch: list[str] = field(default_factory=list)
    order_differs: bool = False
    ok: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "prefix": self.prefix,
            "declared": list(self.declared),
            "text_order": list(self.text_order),
            "mapping": {str(k): int(v) for k, v in sorted(
                ((int(key), value) for key, value in self.mapping.items()))},
            "duplicates": list(self.duplicates),
            "gaps": list(self.gaps),
            "unresolved": list(self.unresolved),
            "unreferenced": list(self.unreferenced),
            "skipped": list(self.skipped),
            "id_number_mismatch": list(self.id_number_mismatch),
            "order_differs": self.order_differs,
            "ok": self.ok,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "NumberingResult":
        mapping: dict[str, int] = {}
        for key, value in _as_mapping(payload.get("mapping")).items():
            number = _as_int_or_none(key)
            unified = _as_int_or_none(value)
            if number is not None and unified is not None:
                mapping[str(number)] = unified
        return cls(
            kind=_as_str(payload.get("kind")) or "figure",
            prefix=_as_str(payload.get("prefix")) or "Figure",
            declared=[n for n in (_as_int_or_none(x)
                                  for x in (payload.get("declared") or []))
                      if n is not None],
            text_order=[n for n in (_as_int_or_none(x)
                                    for x in (payload.get("text_order") or []))
                        if n is not None],
            mapping=mapping,
            duplicates=[n for n in (_as_int_or_none(x)
                                    for x in (payload.get("duplicates") or []))
                        if n is not None],
            gaps=[n for n in (_as_int_or_none(x)
                              for x in (payload.get("gaps") or []))
                  if n is not None],
            unresolved=[n for n in (_as_int_or_none(x)
                                    for x in (payload.get("unresolved") or []))
                        if n is not None],
            unreferenced=_as_str_list(payload.get("unreferenced")),
            skipped=_as_str_list(payload.get("skipped")),
            id_number_mismatch=_as_str_list(payload.get("id_number_mismatch")),
            order_differs=bool(payload.get("order_differs")),
            ok=bool(payload.get("ok")),
        )

    def unified_label(self, number: int) -> str:
        """统一标签文本，例如 ``Figure 3``。"""
        return f"{self.prefix} {int(number)}"

    def label_of(self, declared_number: int) -> str:
        """把声明编号映射成统一标签；未映射时返回空串（不编造编号）。"""
        unified = self.mapping.get(str(int(declared_number)))
        return self.unified_label(unified) if unified else ""


@dataclass
class CitationResult:
    """引用解析结果：首现顺序、编号、未解析键、悬空文献、重复键、DOI 问题。"""

    order: list[str] = field(default_factory=list)
    numbers: dict[str, int] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)
    dangling: list[str] = field(default_factory=list)
    duplicate_refs: list[str] = field(default_factory=list)
    malformed_doi: list[str] = field(default_factory=list)
    declared_unresolved: list[str] = field(default_factory=list)
    reference_order: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "order": list(self.order),
            "numbers": {str(k): int(v) for k, v in sorted(self.numbers.items())},
            "unresolved": list(self.unresolved),
            "dangling": list(self.dangling),
            "duplicate_refs": list(self.duplicate_refs),
            "malformed_doi": list(self.malformed_doi),
            "declared_unresolved": list(self.declared_unresolved),
            "reference_order": list(self.reference_order),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CitationResult":
        numbers: dict[str, int] = {}
        for key, value in _as_mapping(payload.get("numbers")).items():
            number = _as_int_or_none(value)
            if number is not None:
                numbers[_as_str(key)] = number
        return cls(
            order=_as_str_list(payload.get("order")),
            numbers=numbers,
            unresolved=_as_str_list(payload.get("unresolved")),
            dangling=_as_str_list(payload.get("dangling")),
            duplicate_refs=_as_str_list(payload.get("duplicate_refs")),
            malformed_doi=_as_str_list(payload.get("malformed_doi")),
            declared_unresolved=_as_str_list(payload.get("declared_unresolved")),
            reference_order=_as_str_list(payload.get("reference_order")),
        )


@dataclass
class PDFDocument:
    """装配完成的 PDF 字节 + 可复核的布局元数据。"""

    payload: bytes = b""
    object_offsets: dict[int, int] = field(default_factory=dict)
    xref_offset: int = 0
    object_count: int = 0
    size: int = 0
    root_id: int = 1
    info_id: int = 0
    page_count: int = 0
    title: str = ""
    author: str = ""
    physical_lines: int = 0

    @property
    def byte_length(self) -> int:
        return len(self.payload)


@dataclass
class IntegrationBundle:
    """一次全文整合的完整结构化结果。"""

    manuscript: dict[str, Any] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)
    source_sections: list[Section] = field(default_factory=list)
    terms: list[TermEntry] = field(default_factory=list)
    symbols: list[SymbolEntry] = field(default_factory=list)
    figures: list[FigureItem] = field(default_factory=list)
    tables: list[TableItem] = field(default_factory=list)
    references: list[ReferenceEntry] = field(default_factory=list)
    variant_map: dict[str, str] = field(default_factory=dict)
    variant_chains: list[dict[str, Any]] = field(default_factory=list)
    variant_cycles: list[dict[str, Any]] = field(default_factory=list)
    variant_conflicts: list[dict[str, Any]] = field(default_factory=list)
    residuals: dict[str, list[str]] = field(default_factory=dict)
    replacements: dict[str, int] = field(default_factory=dict)
    near_variants: list[dict[str, Any]] = field(default_factory=list)
    symbol_usage: list[dict[str, Any]] = field(default_factory=list)
    figure_numbering: NumberingResult = field(default_factory=NumberingResult)
    table_numbering: NumberingResult = field(default_factory=NumberingResult)
    citations: CitationResult = field(default_factory=CitationResult)
    issues: list[Issue] = field(default_factory=list)
    upstream: dict[str, Any] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    generated_at: str = ""
    source_notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "manuscript": dict(self.manuscript),
            "sections": [item.to_dict() for item in self.sections],
            "source_sections": [item.to_dict() for item in self.source_sections],
            "terms": [item.to_dict() for item in self.terms],
            "symbols": [item.to_dict() for item in self.symbols],
            "figures": [item.to_dict() for item in self.figures],
            "tables": [item.to_dict() for item in self.tables],
            "references": [item.to_dict() for item in self.references],
            "variant_map": dict(sorted(self.variant_map.items())),
            "variant_chains": [dict(item) for item in self.variant_chains],
            "variant_cycles": [dict(item) for item in self.variant_cycles],
            "variant_conflicts": [dict(item) for item in self.variant_conflicts],
            "residuals": {k: list(v) for k, v in sorted(self.residuals.items())},
            "replacements": {k: int(v) for k, v in sorted(
                self.replacements.items())},
            "near_variants": [dict(item) for item in self.near_variants],
            "symbol_usage": [dict(item) for item in self.symbol_usage],
            "figure_numbering": self.figure_numbering.to_dict(),
            "table_numbering": self.table_numbering.to_dict(),
            "citations": self.citations.to_dict(),
            "issues": [item.to_dict() for item in self.issues],
            "upstream": dict(self.upstream),
            "stats": dict(self.stats),
            "fingerprint": self.fingerprint,
            "generated_at": self.generated_at,
            "source_notice": self.source_notice,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "IntegrationBundle":
        return cls(
            manuscript=_as_mapping(payload.get("manuscript")),
            sections=[Section.from_dict(item) for item in
                      (payload.get("sections") or [])],
            source_sections=[Section.from_dict(item) for item in
                             (payload.get("source_sections") or [])],
            terms=[TermEntry.from_dict(item) for item in
                   (payload.get("terms") or [])],
            symbols=[SymbolEntry.from_dict(item) for item in
                     (payload.get("symbols") or [])],
            figures=[FigureItem.from_dict(item) for item in
                     (payload.get("figures") or [])],
            tables=[TableItem.from_dict(item) for item in
                    (payload.get("tables") or [])],
            references=[ReferenceEntry.from_dict(item) for item in
                        (payload.get("references") or [])],
            variant_map={str(k): _as_str(v) for k, v in
                         _as_mapping(payload.get("variant_map")).items()},
            variant_chains=[dict(item) for item in
                            (payload.get("variant_chains") or [])],
            variant_cycles=[dict(item) for item in
                            (payload.get("variant_cycles") or [])],
            variant_conflicts=[dict(item) for item in
                               (payload.get("variant_conflicts") or [])],
            residuals={str(k): _as_str_list(v) for k, v in
                       _as_mapping(payload.get("residuals")).items()},
            replacements={str(k): int(_as_int_or_none(v) or 0) for k, v in
                          _as_mapping(payload.get("replacements")).items()},
            near_variants=[dict(item) for item in
                           (payload.get("near_variants") or [])],
            symbol_usage=[dict(item) for item in
                          (payload.get("symbol_usage") or [])],
            figure_numbering=NumberingResult.from_dict(
                _as_mapping(payload.get("figure_numbering"))),
            table_numbering=NumberingResult.from_dict(
                _as_mapping(payload.get("table_numbering"))),
            citations=CitationResult.from_dict(
                _as_mapping(payload.get("citations"))),
            issues=[Issue.from_dict(item) for item in
                    (payload.get("issues") or [])],
            upstream=_as_mapping(payload.get("upstream")),
            stats=_as_mapping(payload.get("stats")),
            fingerprint=_as_str(payload.get("fingerprint")),
            generated_at=_as_str(payload.get("generated_at")),
            source_notice=_as_str(payload.get("source_notice")),
        )

    def issues_by_severity(self, severity: str) -> list[Issue]:
        """按严重度过滤问题（保持确定性排序）。"""
        return [item for item in self.issues if item.severity == severity]


# ---------------------------------------------------------------------------
# 4. 术语统一：变体索引、链闭包、单遍最长替换、残留与近似变体
# ---------------------------------------------------------------------------


def build_variant_index(terms: Sequence[TermEntry]) -> tuple[
        dict[str, str], list[dict[str, Any]]]:
    """构建 变体→规范形 索引，并检测"一变体多规范形"冲突。

    冲突项不写入索引（宁可保留原文，也不猜哪个规范形正确），
    由调用方转成 error 级问题写入清单。
    """
    mapping: dict[str, str] = {}
    conflicts: list[dict[str, Any]] = []
    for term in terms:
        canonical = term.canonical.strip()
        for variant in term.variants:
            surface = variant.strip()
            if not surface or surface == canonical:
                continue
            existing = mapping.get(surface)
            if existing is not None and existing != canonical:
                conflicts.append({
                    "type": "variant_multi_canonical",
                    "variant": surface,
                    "canonicals": sorted({existing, canonical}),
                })
                continue
            mapping[surface] = canonical
    return mapping, conflicts


def resolve_variant_chains(mapping: Mapping[str, str]) -> tuple[
        dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    """对 变体→规范形 做传递闭包，返回 (解析表, 链记录, 环记录)。

    例：``DL→深度学习网络``、``深度学习网络→深度学习`` 得到 ``DL→深度学习``。
    出现环时不解析该变体（保留原文）并记录环路径，绝不静默截断。
    """
    resolved: dict[str, str] = {}
    chains: list[dict[str, Any]] = []
    cycles: list[dict[str, Any]] = []
    seen_cycles: set[frozenset[str]] = set()
    for variant in sorted(mapping):
        path = [variant]
        seen = {variant}
        current = mapping[variant]
        cycle = False
        while current in mapping and mapping[current] != current:
            if current in seen:
                cycle = True
                break
            seen.add(current)
            path.append(current)
            current = mapping[current]
            if len(path) > MAX_VARIANT_CHAIN:
                cycle = True
                break
        if cycle:
            signature = frozenset(path)
            if signature not in seen_cycles:
                seen_cycles.add(signature)
                cycles.append({"variant": variant, "path": path})
            continue
        if current == variant:
            continue
        resolved[variant] = current
        if len(path) > 1:
            chains.append({"variant": variant, "path": path + [current]})
    return resolved, chains, cycles


def canonicalize_text(text: str, resolved: Mapping[str, str]) -> tuple[
        str, dict[str, int], int]:
    """单遍、最长优先地把变体改写为规范形。

    为什么"单遍"很重要：如果逐个 ``str.replace``，先替换出的规范形可能再次
    命中后面的变体（例如规范形本身含变体子串），产生级联污染。这里用一条
    按长度降序排列的交替正则，一次扫描完成替换，替换产物不再被扫描。
    """
    pairs = [(variant, canonical) for variant, canonical in resolved.items()
             if variant and variant != canonical]
    if not pairs:
        return _as_str(text), {}, 0
    pairs.sort(key=lambda item: (-len(item[0]), item[0]))
    pattern = re.compile("|".join(re.escape(variant) for variant, _ in pairs))
    counts: dict[str, int] = {}

    def _substitute(match: "re.Match[str]") -> str:
        surface = match.group(0)
        canonical = resolved.get(surface, surface)
        counts[canonical] = counts.get(canonical, 0) + 1
        return canonical

    rewritten = pattern.sub(_substitute, _as_str(text))
    return rewritten, counts, sum(counts.values())


def mask_canonical_spans(text: str, canonicals: Iterable[str]) -> str:
    """把规范形的每个字符替换为私有区哨兵（等长），供残留变体检索。

    等长遮蔽保证位置与长度信息不变，同时让"变体是规范形子串"的情况
    不会被误判成残留（例如规范形"深度学习"里含变体"学习"）。
    """
    forms = sorted({form for form in canonicals if form}, key=len, reverse=True)
    if not forms:
        return _as_str(text)
    pattern = re.compile("|".join(re.escape(form) for form in forms))
    return pattern.sub(lambda m: MASK_SENTINEL * len(m.group(0)), _as_str(text))


def residual_variants(text: str, resolved: Mapping[str, str]) -> list[str]:
    """在遮蔽规范形后的文本里检索变体，返回仍然残留的变体列表。"""
    canonicals = set(resolved.values())
    masked = mask_canonical_spans(text, canonicals)
    hits: list[str] = []
    for variant in sorted(resolved):
        if variant == resolved[variant]:
            continue
        if count_occurrences(masked, variant) > 0:
            hits.append(variant)
    return hits


def candidate_near_variants(text: str, declared: Iterable[str], *,
                            threshold: float = DEFAULT_NEAR_VARIANT_SIMILARITY,
                            limit: int = DEFAULT_NEAR_VARIANT_LIMIT
                            ) -> list[dict[str, Any]]:
    """在正文中寻找"未声明但形似"的字符串，作为变体漏登记的提示。

    算法：对每个 CJK 连续块按已声明词长滑窗，对拉丁记号整体比较，用
    归一化编辑距离相似度打分；相似度 ≥ threshold 且不等于任何已声明写法
    才入选。这是提示性信息（warning），不改变正文，也不冒充术语判定。
    """
    declared_forms = sorted({form for form in declared if form})
    if not declared_forms:
        return []
    lengths = sorted({len(form) for form in declared_forms if len(form) >= 2})
    if not lengths:
        return []
    found: dict[str, float] = {}
    for run in CJK_RUN_PATTERN.findall(_as_str(text)):
        for length in lengths:
            if len(run) < length:
                continue
            for start in range(0, len(run) - length + 1):
                window = run[start:start + length]
                if window in declared_forms:
                    continue
                best = max(normalized_similarity(window, form)
                           for form in declared_forms)
                if best >= threshold and best < 1.0:
                    previous = found.get(window)
                    if previous is None or best > previous:
                        found[window] = best
    for token in LATIN_TOKEN_PATTERN.findall(_as_str(text)):
        if token in declared_forms:
            continue
        best = max(normalized_similarity(token, form)
                   for form in declared_forms)
        if threshold <= best < 1.0:
            previous = found.get(token)
            if previous is None or best > previous:
                found[token] = best
    ordered = sorted(found.items(), key=lambda item: (-round(item[1], 6),
                                                      item[0]))
    return [{"surface": surface, "similarity": round(similarity, 6)}
            for surface, similarity in ordered[:limit]]


def term_occurrence_matrix(sections: Sequence[Section],
                           terms: Sequence[TermEntry]) -> list[dict[str, Any]]:
    """统计每个规范形在各章节的出现次数（用于核对术语是否真的被使用）。"""
    rows: list[dict[str, Any]] = []
    for term in terms:
        per_section: dict[str, int] = {}
        total = 0
        for section in sections:
            count = count_occurrences(section.body, term.canonical)
            if count:
                per_section[section.id] = count
            total += count
        rows.append({
            "canonical": term.canonical,
            "definition": term.definition,
            "declared_scope": list(term.scope),
            "occurrences": total,
            "per_section": per_section,
            "used_in_declared_scope": sorted(
                set(per_section) & set(term.scope)) if term.scope else [],
            "outside_scope": sorted(set(per_section) - set(term.scope))
            if term.scope else [],
        })
    return rows


# ---------------------------------------------------------------------------
# 5. 符号表：边界感知计数、未定义/未使用/同符号两义
# ---------------------------------------------------------------------------


def symbol_pattern(symbol: str) -> "re.Pattern[str]":
    """为一个符号构建检索正则。

    以 ASCII 字母数字开头的符号（如 ``x``、``x_i``、``SE``）加标识符边界，
    避免 ``x`` 命中 ``xyz``；希腊字母/数学符号按字面匹配。
    """
    text = _as_str(symbol).strip()
    if not text:
        raise SymbolTableError("符号不可为空")
    body = re.escape(text)
    first = text[0]
    if first.isascii() and first.isalnum():
        return re.compile(r"(?<![A-Za-z0-9_])" + body + r"(?![A-Za-z0-9_])")
    return re.compile(body)


def count_symbol(text: str, symbol: str) -> int:
    """按符号边界统计出现次数。"""
    return len(symbol_pattern(symbol).findall(_as_str(text)))


def symbol_usage_matrix(sections: Sequence[Section],
                        symbols: Sequence[SymbolEntry]
                        ) -> tuple[list[dict[str, Any]], list[str]]:
    """统计符号使用情况，返回 (逐符号明细, 被使用但未定义的符号列表)。"""
    rows: list[dict[str, Any]] = []
    for entry in symbols:
        per_section: dict[str, int] = {}
        total = 0
        for section in sections:
            count = count_symbol(section.body, entry.symbol)
            if count:
                per_section[section.id] = count
            total += count
        rows.append({
            "symbol": entry.symbol,
            "meaning": entry.meaning,
            "unit": entry.unit,
            "scope": entry.scope,
            "occurrences": total,
            "per_section": per_section,
            "defined": True,
            "used": total > 0,
        })
    undefined: list[str] = []
    defined = {entry.symbol for entry in symbols}
    for section in sections:
        body = _as_str(section.body)
        for token in LATIN_TOKEN_PATTERN.findall(body):
            if token in defined:
                continue
            # 只在"看起来像单字母/带下标的数学符号"时才视为候选未定义符号，
            # 避免把普通英文词当成符号（这是保守判据，宁可少报）。
            if len(token) == 1 or "_" in token:
                if count_symbol(body, token) > 0:
                    undefined.append(token)
        # 希腊字母符号（α/β/θ…）没有词边界概念，按字符逐个核对定义。
        for greek in GREEK_SYMBOL_PATTERN.findall(body):
            if greek not in defined and greek not in undefined:
                undefined.append(greek)
    unique_undefined: list[str] = []
    for token in undefined:
        if token not in unique_undefined:
            unique_undefined.append(token)
    for token in unique_undefined:
        rows.append({
            "symbol": token,
            "meaning": "",
            "unit": "",
            "scope": "",
            "occurrences": sum(count_symbol(section.body, token)
                               for section in sections),
            "per_section": {section.id: count_symbol(section.body, token)
                            for section in sections
                            if count_symbol(section.body, token)},
            "defined": False,
            "used": True,
        })
    return rows, unique_undefined


def symbol_defined_but_unused(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """有定义但正文从未使用的符号（提示级，不阻断）。"""
    return sorted(str(row["symbol"]) for row in rows
                  if row.get("defined") and not row.get("used"))


# ---------------------------------------------------------------------------
# 6. 图/表编号：阅读顺序抽取、映射、缺陷检测、正文改写
# ---------------------------------------------------------------------------


def label_number(label: str, pattern: "re.Pattern[str]") -> int | None:
    """从标签文本（如 ``Fig1`` / ``Table 03`` / ``图2``）里解析编号。"""
    match = pattern.search(_as_str(label))
    if not match:
        return None
    try:
        return int(match.group(1))
    except (TypeError, ValueError, IndexError):
        return None


def numbers_in_text(bodies: Sequence[str],
                    pattern: "re.Pattern[str]") -> tuple[list[int], dict[int, str]]:
    """按阅读顺序抽取编号，返回 (首现顺序, {编号: 所在章节索引})。"""
    first_position: dict[int, tuple[int, int]] = {}
    for index, body in enumerate(bodies):
        for match in pattern.finditer(_as_str(body)):
            number = int(match.group(1))
            if number not in first_position:
                first_position[number] = (index, match.start())
    ordered = [number for number, _ in sorted(first_position.items(),
                                              key=lambda item: item[1])]
    section_of = {number: f"section_index_{position[0]}"
                  for number, position in first_position.items()}
    return ordered, section_of


def assign_numbering(bodies: Sequence[str], items: Sequence[Any], *,
                     kind: str, prefix: str) -> NumberingResult:
    """按"正文首现顺序"给图/表统一编号，并检测连续性缺陷。

    真实计算步骤：
        1. 解析声明编号（``declared_number`` 优先，其次从 id 解析）；
        2. 按阅读顺序抽取正文引用编号；
        3. 首现顺序 + 未被引用项（按声明顺序补在末尾）构成统一顺序；
        4. 映射 旧编号→新编号；缺号 = 1..max 中未声明者；重号 = 声明重复；
        5. 悬空引用 = 正文引用了未声明的编号；未被引用 = 声明项未在正文出现；
        6. ok = 无重号/缺号/悬空/冲突/跳过，且新编号恰为 1..N。
    """
    pattern = FIGURE_REF_PATTERN if kind == "figure" else TABLE_REF_PATTERN
    declared: list[int] = []
    skipped: list[str] = []
    mismatches: list[str] = []
    for item in items:
        identifier = _as_str(getattr(item, "id", "")).strip()
        explicit = getattr(item, "declared_number", None)
        from_id = label_number(identifier, pattern)
        if explicit is None and from_id is None:
            skipped.append(identifier)
            continue
        number = explicit if explicit is not None else from_id
        if number is None:
            skipped.append(identifier)
            continue
        if explicit is not None and from_id is not None and explicit != from_id:
            mismatches.append(
                f"{identifier}: declared_number={explicit} id_number={from_id}")
        declared.append(int(number))

    text_order, _section_of = numbers_in_text(bodies, pattern)
    declared_set = set(declared)
    order: list[int] = [number for number in text_order
                        if number in declared_set]
    for number in declared:
        if number not in order:
            order.append(number)
    mapping = {str(number): index + 1
               for index, number in enumerate(order)}

    duplicates: list[int] = []
    for number in sorted(declared_set):
        if declared.count(number) > 1:
            duplicates.append(number)
    gaps: list[int] = []
    if declared:
        for number in range(1, max(declared) + 1):
            if number not in declared_set:
                gaps.append(number)
    unresolved = [number for number in text_order
                  if number not in declared_set]
    unreferenced = []
    for item in items:
        identifier = _as_str(getattr(item, "id", "")).strip()
        number = getattr(item, "declared_number", None)
        if number is None:
            number = label_number(identifier, pattern)
        if number is None:
            continue
        if int(number) not in text_order:
            unreferenced.append(identifier)
    order_differs = bool(text_order) and text_order != [
        number for number in declared if number in text_order]

    result = NumberingResult(
        kind=kind, prefix=prefix, declared=declared, text_order=text_order,
        mapping=mapping, duplicates=duplicates, gaps=gaps,
        unresolved=unresolved, unreferenced=unreferenced, skipped=skipped,
        id_number_mismatch=mismatches, order_differs=order_differs)
    result.ok = (not duplicates and not gaps and not unresolved
                 and not skipped and not mismatches
                 and dense_numbers(mapping.values())
                 and bool(declared))
    return result


def rewrite_numbering_labels(text: str, pattern: "re.Pattern[str]",
                             numbering: NumberingResult) -> tuple[str, int]:
    """把正文里的旧图/表编号改写为统一前缀 + 新编号，返回 (新文本, 改写次数)。"""
    if not numbering.mapping:
        return _as_str(text), 0
    rewritten = 0

    def _replace(match: "re.Match[str]") -> str:
        nonlocal rewritten
        old = int(match.group(1))
        unified = numbering.mapping.get(str(old))
        if unified is None:
            return match.group(0)
        rewritten += 1
        return numbering.unified_label(unified)

    return pattern.sub(_replace, _as_str(text)), rewritten


def numbering_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """图/表编号映射明细（供 CSV 复核）。"""
    rows: list[dict[str, Any]] = []
    for kind, items, result in (
            ("figure", bundle.figures, bundle.figure_numbering),
            ("table", bundle.tables, bundle.table_numbering)):
        pattern = FIGURE_REF_PATTERN if kind == "figure" else TABLE_REF_PATTERN
        position = {number: index + 1
                    for index, number in enumerate(result.text_order)}
        for item in items:
            identifier = _as_str(getattr(item, "id", "")).strip()
            declared = getattr(item, "declared_number", None)
            if declared is None:
                declared = label_number(identifier, pattern)
            unified = result.mapping.get(str(int(declared))) \
                if declared is not None else None
            rows.append({
                "kind": kind,
                "source_id": identifier,
                "declared_number": declared,
                "text_position": position.get(int(declared), 0)
                if declared is not None else 0,
                "unified_number": unified,
                "unified_label": result.unified_label(unified)
                if unified else "",
                "referenced": bool(identifier and identifier
                                   not in result.unreferenced),
                "caption": _as_str(getattr(item, "caption", "")),
            })
    return rows


# ---------------------------------------------------------------------------
# 7. 引用解析：方括号组 / 裸键、首现编号、未解析与悬空、DOI 形态
# ---------------------------------------------------------------------------


def _looks_like_key(token: str) -> bool:
    """键形态判据：字母开头、长度 >= 2、只含键允许字符、且包含数字。"""
    text = normalize_key(token)
    if not KEY_SHAPE_PATTERN.match("@" + text if text else ""):
        return False
    return bool(KEY_DIGIT_PATTERN.search(text))


def extract_bracket_keys(text: str) -> list[tuple[int, str]]:
    """抽取方括号引用组里的键，返回 [(组起始位置, 键)]（保持出现顺序）。

    只接受"像引用键"的记号（含数字、无空格），避免把普通化学式或区间
    误当引用；组内允许 ``@`` 前缀与 ``;``/``,`` 分隔。
    """
    found: list[tuple[int, str]] = []
    for match in BRACKET_GROUP_PATTERN.finditer(_as_str(text)):
        group = match.group(1)
        for token in CITATION_SPLIT_PATTERN.split(group):
            candidate = token.strip()
            if not candidate:
                continue
            if not _looks_like_key(candidate):
                continue
            found.append((match.start(), normalize_key(candidate)))
    return found


def known_key_positions(text: str, keys: Iterable[str]) -> list[tuple[int, str]]:
    """在文本里定位已知引用键（裸键或组内键），返回 [(位置, 键)]。"""
    haystack = _as_str(text)
    found: list[tuple[int, str]] = []
    ordered = sorted({normalize_key(key) for key in keys if normalize_key(key)},
                     key=lambda key: (-len(key), key))
    if not ordered:
        return found
    pattern = re.compile(
        r"(?<![A-Za-z0-9])(" + "|".join(re.escape(key) for key in ordered)
        + r")(?![A-Za-z0-9])")
    for match in pattern.finditer(haystack):
        found.append((match.start(), match.group(1)))
    return found


def collect_cited_keys(bodies: Sequence[str], known_keys: Iterable[str]
                       ) -> list[str]:
    """按首次出现位置收集引用键（组内未知键也纳入，用于报告未解析）。"""
    positions: dict[str, int] = {}
    offset = 0
    for body in bodies:
        for start, key in extract_bracket_keys(body):
            absolute = offset + start
            if key not in positions:
                positions[key] = absolute
        for start, key in known_key_positions(_as_str(body), known_keys):
            absolute = offset + start
            if key not in positions:
                positions[key] = absolute
        offset += len(_as_str(body)) + 1
    return [key for key, _ in sorted(positions.items(),
                                     key=lambda item: item[1])]


def doi_wellformed(doi: str) -> bool:
    """DOI 形态校验：``10.`` + 4..9 位注册号 + ``/`` + 非空后缀（不联网核验）。"""
    return bool(DOI_PATTERN.match(_as_str(doi).strip()))


def resolve_citations(bodies: Sequence[str],
                      references: Sequence[ReferenceEntry],
                      declared_keys: Sequence[str] = ()) -> CitationResult:
    """解析引用：编号、未解析键、悬空文献、重复键、DOI 形态、声明键缺文献。"""
    unique_refs: dict[str, ReferenceEntry] = {}
    duplicate_refs: list[str] = []
    for reference in references:
        key = normalize_key(reference.key)
        if not key:
            raise CitationResolutionError("参考文献存在空键，无法建立引用映射")
        if key in unique_refs:
            duplicate_refs.append(key)
            continue
        unique_refs[key] = reference
    known = sorted(unique_refs)
    cited = collect_cited_keys(bodies, known)
    numbers: dict[str, int] = {}
    for index, key in enumerate(cited, 1):
        numbers[key] = index
    unresolved = [key for key in cited if key not in unique_refs]
    dangling = [key for key in known if key not in numbers]
    malformed = [key for key, reference in sorted(unique_refs.items())
                 if reference.doi and not doi_wellformed(reference.doi)]
    declared_unresolved = [normalize_key(key) for key in declared_keys
                           if normalize_key(key) and
                           normalize_key(key) not in unique_refs]
    ordered_refs = [key for key in cited if key in unique_refs]
    ordered_refs += [key for key in known if key not in ordered_refs]
    return CitationResult(
        order=cited, numbers=numbers, unresolved=unresolved,
        dangling=dangling, duplicate_refs=duplicate_refs,
        malformed_doi=malformed, declared_unresolved=declared_unresolved,
        reference_order=ordered_refs)


def rewrite_citations(text: str, numbers: Mapping[str, int],
                      known_keys: Iterable[str]) -> tuple[str, int]:
    """把方括号引用组与裸键改写为数值引用，返回 (新文本, 改写次数)。

    组内未知键原样保留（不删除），这样"未解析"在正文里仍然可见。
    """
    if not numbers:
        return _as_str(text), 0
    changed = 0

    def _replace_group(match: "re.Match[str]") -> str:
        nonlocal changed
        group = match.group(1)
        tokens = [token.strip() for token in CITATION_SPLIT_PATTERN.split(group)]
        if not any(token and _looks_like_key(token) for token in tokens):
            return match.group(0)
        rendered: list[str] = []
        for token in tokens:
            if not token:
                continue
            key = normalize_key(token)
            if key in numbers:
                rendered.append(str(numbers[key]))
                changed += 1
            else:
                rendered.append(token)
        if not rendered:
            return match.group(0)
        return "[" + ", ".join(rendered) + "]"

    rewritten = BRACKET_GROUP_PATTERN.sub(_replace_group, _as_str(text))

    ordered = sorted({normalize_key(key) for key in known_keys
                      if normalize_key(key) in numbers},
                     key=lambda key: (-len(key), key))
    if ordered:
        pattern = re.compile(
            r"(?<![A-Za-z0-9])(" + "|".join(re.escape(k) for k in ordered)
            + r")(?![A-Za-z0-9])")

        def _replace_bare(match: "re.Match[str]") -> str:
            nonlocal changed
            key = match.group(1)
            number = numbers.get(key)
            if number is None:
                return match.group(0)
            changed += 1
            return f"[{number}]"

        rewritten = pattern.sub(_replace_bare, rewritten)
    return rewritten, changed


def reference_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """参考文献明细（编号、是否被引用、DOI 形态）。"""
    by_key = {normalize_key(ref.key): ref for ref in bundle.references}
    rows: list[dict[str, Any]] = []
    for index, key in enumerate(bundle.citations.reference_order, 1):
        reference = by_key.get(key)
        rows.append({
            "number": bundle.citations.numbers.get(key, index),
            "key": key,
            "cited": key in bundle.citations.numbers,
            "title": _as_str(reference.title) if reference else "",
            "doi": _as_str(reference.doi) if reference else "",
            "year": reference.year if reference else None,
            "doi_wellformed": doi_wellformed(reference.doi)
            if reference else False,
        })
    return rows


# ---------------------------------------------------------------------------
# 8. 输入解析
# ---------------------------------------------------------------------------


def parse_sections(payload: Mapping[str, Any]) -> list[Section]:
    """解析章节列表：id 唯一、标题非空、正文达最小长度，并按 order 稳定排序。"""
    raw_sections = _require_sequence(payload.get("sections"), where="sections")
    sections: list[Section] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_sections):
        if not isinstance(raw, Mapping):
            raise DraftSchemaError(f"sections 第 {index + 1} 项不是对象")
        section = Section.from_dict(raw)
        if not section.id:
            raise DraftSchemaError(f"sections 第 {index + 1} 项缺 id")
        if section.id in seen_ids:
            raise DraftSchemaError(f"章节 id 重复：{section.id}")
        if not section.title:
            raise DraftSchemaError(f"章节 {section.id} 缺标题")
        if len(section.body.strip()) < MIN_SECTION_BODY_CHARS:
            raise DraftSchemaError(
                f"章节 {section.id} 正文过短（<{MIN_SECTION_BODY_CHARS} 字符），"
                "拒绝用空章节拼装全文")
        if section.order <= 0:
            section.order = index + 1
        seen_ids.add(section.id)
        sections.append(section)
    return sorted(sections, key=lambda item: (item.order, item.id))


def parse_terms(payload: Mapping[str, Any]) -> list[TermEntry]:
    """解析术语表：规范形非空且唯一，变体不得等于规范形本身。"""
    raw = payload.get("term_table")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)) or not raw:
        raise TermTableError("term_table 存在但不是非空列表")
    terms: list[TermEntry] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise TermTableError(f"term_table 第 {index + 1} 项不是对象")
        term = TermEntry.from_dict(item)
        if not term.canonical:
            raise TermTableError(f"term_table 第 {index + 1} 项缺 canonical")
        if term.canonical in seen:
            raise TermTableError(f"规范形重复：{term.canonical}")
        term.variants = [variant for variant in term.variants
                         if variant != term.canonical]
        seen.add(term.canonical)
        terms.append(term)
    return terms


def parse_symbols(payload: Mapping[str, Any]) -> list[SymbolEntry]:
    """解析符号表：符号与含义都不得为空。"""
    raw = payload.get("symbol_table")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)) or not raw:
        raise SymbolTableError("symbol_table 存在但不是非空列表")
    symbols: list[SymbolEntry] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise SymbolTableError(f"symbol_table 第 {index + 1} 项不是对象")
        entry = SymbolEntry.from_dict(item)
        if not entry.symbol:
            raise SymbolTableError(f"symbol_table 第 {index + 1} 项缺 symbol")
        if not entry.meaning:
            raise SymbolTableError(
                f"符号 {entry.symbol} 缺含义（拒绝空定义进入符号表）")
        symbols.append(entry)
    return symbols


def parse_figures(payload: Mapping[str, Any]) -> list[FigureItem]:
    """解析图声明（允许为空：纯文字稿）。"""
    raw = payload.get("figures")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DraftSchemaError("figures 必须是列表")
    figures: list[FigureItem] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DraftSchemaError(f"figures 第 {index + 1} 项不是对象")
        figure = FigureItem.from_dict(item)
        if not figure.id:
            raise DraftSchemaError(f"figures 第 {index + 1} 项缺 id")
        figures.append(figure)
    return figures


def parse_tables(payload: Mapping[str, Any]) -> list[TableItem]:
    """解析表声明（允许为空）。"""
    raw = payload.get("tables")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DraftSchemaError("tables 必须是列表")
    tables: list[TableItem] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DraftSchemaError(f"tables 第 {index + 1} 项不是对象")
        table = TableItem.from_dict(item)
        if not table.id:
            raise DraftSchemaError(f"tables 第 {index + 1} 项缺 id")
        tables.append(table)
    return tables


def parse_references(payload: Mapping[str, Any]) -> list[ReferenceEntry]:
    """解析参考文献：键非空（重复键在解析阶段记录，不在此抛错）。"""
    raw = payload.get("references")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DraftSchemaError("references 必须是列表")
    references: list[ReferenceEntry] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise DraftSchemaError(f"references 第 {index + 1} 项不是对象")
        reference = ReferenceEntry.from_dict(item)
        if not reference.key:
            raise DraftSchemaError(f"references 第 {index + 1} 项缺 key")
        references.append(reference)
    return references


def parse_numbering_config(payload: Mapping[str, Any]) -> dict[str, Any]:
    """解析编号口径（前缀与起始号），并做最小合法性校验。"""
    raw = _as_mapping(payload.get("numbering"))
    figure_prefix = _as_str(raw.get("figure_prefix")).strip() or "Figure"
    table_prefix = _as_str(raw.get("table_prefix")).strip() or "Table"
    start = _as_int_or_none(raw.get("start")) or 1
    if start != 1:
        raise NumberingError(
            f"统一编号必须从 1 开始（收到 {start}），否则连续性判定无意义")
    if not figure_prefix.isascii() or not table_prefix.isascii():
        raise NumberingError("图表前缀必须是 ASCII（PDF 内容流限制）")
    return {"figure_prefix": figure_prefix, "table_prefix": table_prefix,
            "start": start}


def effective_config(ctx: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    """合并默认阈值、输入 thresholds 与 ctx.config_value 覆盖。"""
    thresholds = _as_mapping(payload.get("thresholds"))
    similarity = _as_float(
        ctx.config_value("draft_near_variant_similarity",
                         thresholds.get("near_variant_similarity",
                                        DEFAULT_NEAR_VARIANT_SIMILARITY)),
        DEFAULT_NEAR_VARIANT_SIMILARITY)
    if not 0.5 <= similarity < 1.0:
        raise TermTableError(
            f"近似变体阈值必须在 [0.5, 1.0) 内，收到 {similarity}")
    limit = _as_int_or_none(
        ctx.config_value("draft_near_variant_limit",
                         thresholds.get("near_variant_limit",
                                        DEFAULT_NEAR_VARIANT_LIMIT)))
    if limit is None or limit <= 0:
        limit = DEFAULT_NEAR_VARIANT_LIMIT
    return {"near_variant_similarity": similarity,
            "near_variant_limit": limit}


# ---------------------------------------------------------------------------
# 9. 整合主算法
# ---------------------------------------------------------------------------


def build_issues(bundle: "IntegrationBundle") -> list[Issue]:
    """把四层计算的缺陷统一成 Issue 清单（确定性排序）。"""
    issues: list[Issue] = []

    for conflict in bundle.variant_conflicts:
        issues.append(Issue(
            code="term_variant_multi_canonical",
            severity=SEVERITY_ERROR,
            subject=_as_str(conflict.get("variant")),
            detail="同一变体指向多个规范形："
                   + " / ".join(conflict.get("canonicals") or []),
            evidence=ARTIFACT_TERMS))
    for cycle in bundle.variant_cycles:
        issues.append(Issue(
            code="term_chain_cycle",
            severity=SEVERITY_ERROR,
            subject=_as_str(cycle.get("variant")),
            detail="变体链成环，未解析：" + " → ".join(cycle.get("path") or []),
            evidence=ARTIFACT_TERMS))
    for section_id, variants in sorted(bundle.residuals.items()):
        for variant in variants:
            issues.append(Issue(
                code="term_residual_variant",
                severity=SEVERITY_ERROR,
                subject=variant,
                detail=f"章节 {section_id} 统一后仍残留变体写法",
                evidence=ARTIFACT_TERMS))
    for candidate in bundle.near_variants:
        issues.append(Issue(
            code="term_near_variant_candidate",
            severity=SEVERITY_WARNING,
            subject=_as_str(candidate.get("surface")),
            detail="与已声明写法形似但未登记为变体，相似度 "
                   f"{candidate.get('similarity')}",
            evidence=ARTIFACT_TERMS))

    meanings: dict[str, set[str]] = {}
    for entry in bundle.symbols:
        meanings.setdefault(entry.symbol, set()).add(entry.meaning)
    for symbol, values in sorted(meanings.items()):
        if len(values) > 1:
            issues.append(Issue(
                code="symbol_duplicate_definition",
                severity=SEVERITY_ERROR,
                subject=symbol,
                detail="同一符号定义了多个含义：" + " / ".join(sorted(values)),
                evidence=ARTIFACT_SYMBOLS))
    undefined = [row for row in bundle.symbol_usage
                 if not row.get("defined") and row.get("used")]
    for row in undefined:
        issues.append(Issue(
            code="symbol_used_undefined",
            severity=SEVERITY_WARNING,
            subject=_as_str(row.get("symbol")),
            detail="正文使用该符号但符号表未定义（出现 "
                   f"{row.get('occurrences')} 次）",
            evidence=ARTIFACT_SYMBOLS))
    for symbol in symbol_defined_but_unused(bundle.symbol_usage):
        issues.append(Issue(
            code="symbol_defined_unused",
            severity=SEVERITY_INFO,
            subject=symbol,
            detail="符号表已定义但正文未使用",
            evidence=ARTIFACT_SYMBOLS))

    for kind, result in (("figure", bundle.figure_numbering),
                         ("table", bundle.table_numbering)):
        code_prefix = "figure" if kind == "figure" else "table"
        for identifier in result.skipped:
            issues.append(Issue(
                code=f"{code_prefix}_declaration_unparsable",
                severity=SEVERITY_ERROR,
                subject=identifier,
                detail="声明既无 declared_number 也无法从 id 解析编号",
                evidence=ARTIFACT_NUMBERING))
        for number in result.duplicates:
            issues.append(Issue(
                code=f"{code_prefix}_duplicate_number",
                severity=SEVERITY_ERROR,
                subject=f"{kind}:{number}",
                detail="多个声明使用同一编号",
                evidence=ARTIFACT_NUMBERING))
        for number in result.gaps:
            issues.append(Issue(
                code=f"{code_prefix}_number_gap",
                severity=SEVERITY_ERROR,
                subject=f"{kind}:{number}",
                detail="编号序列缺号（1..max 内未声明）",
                evidence=ARTIFACT_NUMBERING))
        for number in result.unresolved:
            issues.append(Issue(
                code=f"{code_prefix}_reference_unresolved",
                severity=SEVERITY_ERROR,
                subject=f"{kind}:{number}",
                detail="正文引用了未声明的编号",
                evidence=ARTIFACT_NUMBERING))
        for identifier in result.unreferenced:
            issues.append(Issue(
                code=f"{code_prefix}_unreferenced",
                severity=SEVERITY_WARNING,
                subject=identifier,
                detail="声明项未在正文中被引用（仍保留在清单末尾）",
                evidence=ARTIFACT_NUMBERING))
        for mismatch in result.id_number_mismatch:
            issues.append(Issue(
                code=f"{code_prefix}_id_number_mismatch",
                severity=SEVERITY_ERROR,
                subject=mismatch.split(":")[0],
                detail="id 解析编号与 declared_number 不一致：" + mismatch,
                evidence=ARTIFACT_NUMBERING))
        if result.order_differs:
            issues.append(Issue(
                code=f"{code_prefix}_order_differs",
                severity=SEVERITY_WARNING,
                subject=kind,
                detail="正文首现顺序与声明顺序不同，已按首现顺序统一编号",
                evidence=ARTIFACT_NUMBERING))

    for key in bundle.citations.unresolved:
        issues.append(Issue(
            code="citation_key_unresolved",
            severity=SEVERITY_ERROR,
            subject=key,
            detail="正文引用键在参考文献表中找不到",
            evidence=ARTIFACT_REFS))
    for key in bundle.citations.duplicate_refs:
        issues.append(Issue(
            code="citation_reference_duplicate",
            severity=SEVERITY_ERROR,
            subject=key,
            detail="参考文献表中该键出现多次",
            evidence=ARTIFACT_REFS))
    for key in bundle.citations.malformed_doi:
        issues.append(Issue(
            code="citation_doi_malformed",
            severity=SEVERITY_WARNING,
            subject=key,
            detail="DOI 不符合 10.<注册号>/<后缀> 形态",
            evidence=ARTIFACT_REFS))
    for key in bundle.citations.declared_unresolved:
        issues.append(Issue(
            code="citation_declared_key_unresolved",
            severity=SEVERITY_ERROR,
            subject=key,
            detail="输入声明的引用键在参考文献表中不存在",
            evidence=ARTIFACT_REFS))

    for source in bundle.upstream.get("sources", []):
        if not source.get("available"):
            issues.append(Issue(
                code="upstream_unavailable",
                severity=SEVERITY_INFO,
                subject=f"step_{source.get('step')}",
                detail=_as_str(source.get("reason")) or "上游产物不可用",
                evidence=ARTIFACT_VERIFICATION))
    for scan in bundle.upstream.get("scans", []):
        drift = scan.get("residual_variants") or []
        if drift:
            issues.append(Issue(
                code="upstream_term_drift",
                severity=SEVERITY_WARNING,
                subject=_as_str(scan.get("label")),
                detail="上游文本仍出现变体写法：" + " / ".join(drift),
                evidence=ARTIFACT_VERIFICATION))

    return sorted(issues, key=lambda item: item.sort_key())


def compute_stats(bundle: "IntegrationBundle") -> dict[str, Any]:
    """统计整合规模与缺陷计数（供 metrics 与验收复算）。"""
    errors = bundle.issues_by_severity(SEVERITY_ERROR)
    warnings = bundle.issues_by_severity(SEVERITY_WARNING)
    infos = bundle.issues_by_severity(SEVERITY_INFO)
    residuals = sum(len(values) for values in bundle.residuals.values())
    undefined = [row for row in bundle.symbol_usage
                 if not row.get("defined") and row.get("used")]
    return {
        "section_count": len(bundle.sections),
        "body_chars": sum(len(section.body) for section in bundle.sections),
        "term_count": len(bundle.terms),
        "variant_count": len(bundle.variant_map),
        "replacement_total": sum(bundle.replacements.values()),
        "residual_variant_total": residuals,
        "near_variant_total": len(bundle.near_variants),
        "symbol_count": len(bundle.symbols),
        "symbol_undefined_total": len(undefined),
        "figure_count": len(bundle.figures),
        "table_count": len(bundle.tables),
        "figure_unresolved_total": len(bundle.figure_numbering.unresolved),
        "table_unresolved_total": len(bundle.table_numbering.unresolved),
        "citation_count": len(bundle.citations.order),
        "reference_count": len(bundle.references),
        "citation_unresolved_total": len(bundle.citations.unresolved),
        "error_total": len(errors),
        "warning_total": len(warnings),
        "info_total": len(infos),
        "issue_total": len(bundle.issues),
        "figure_numbering_ok": bundle.figure_numbering.ok,
        "table_numbering_ok": bundle.table_numbering.ok,
    }


def fingerprint_payload(bundle: "IntegrationBundle") -> dict[str, Any]:
    """指纹载荷：只包含可从产物重算的结构事实（正文哈希、映射、编号）。"""
    return {
        "sections": [{"id": section.id, "title": section.title,
                      "body_sha256": sha256_text(section.body)}
                     for section in bundle.sections],
        "variant_map": dict(sorted(bundle.variant_map.items())),
        "figure_mapping": {k: int(v) for k, v in
                           sorted(bundle.figure_numbering.mapping.items())},
        "table_mapping": {k: int(v) for k, v in
                          sorted(bundle.table_numbering.mapping.items())},
        "citation_numbers": {k: int(v) for k, v in
                             sorted(bundle.citations.numbers.items())},
        "issue_triples": [[issue.severity, issue.code, issue.subject]
                          for issue in bundle.issues],
    }


def bundle_fingerprint(bundle: "IntegrationBundle") -> str:
    """整合结果的 SHA-256 指纹（同输入必同指纹）。"""
    return sha256_obj(fingerprint_payload(bundle))


def scan_upstream_text(text: str, bundle: "IntegrationBundle") -> dict[str, Any]:
    """扫描上游文本里的术语变体与引用键，返回漂移统计（不改上游正文）。"""
    residuals = residual_variants(text, bundle.variant_map)
    known_keys = [reference.key for reference in bundle.references]
    cited = collect_cited_keys([text], known_keys)
    return {"char_count": len(text), "residual_variants": residuals,
            "citation_keys_seen": cited,
            "undefined_symbol_hits": sum(
                count_symbol(text, entry.symbol) for entry in bundle.symbols)}


def integrate(payload: Mapping[str, Any], *,
              config: Mapping[str, Any] | None = None,
              upstream: Mapping[str, Any] | None = None,
              run_ts: str = "") -> IntegrationBundle:
    """执行全文整合，返回结构化结果（纯函数：不写文件、不依赖外部状态）。"""
    settings = dict(config or {})
    similarity = _as_float(settings.get("near_variant_similarity"),
                           DEFAULT_NEAR_VARIANT_SIMILARITY)
    limit = _as_int_or_none(settings.get("near_variant_limit")) \
        or DEFAULT_NEAR_VARIANT_LIMIT

    manuscript = _as_mapping(payload.get("manuscript"))
    sections = parse_sections(payload)
    terms = parse_terms(payload)
    symbols = parse_symbols(payload)
    figures = parse_figures(payload)
    tables = parse_tables(payload)
    references = parse_references(payload)
    numbering_config = parse_numbering_config(payload)
    declared_keys = _as_str_list(payload.get("citation_keys"))

    bundle = IntegrationBundle(
        manuscript=manuscript,
        sections=sections,
        source_sections=[Section.from_dict(item.to_dict()) for item in sections],
        terms=terms,
        symbols=symbols,
        figures=figures,
        tables=tables,
        references=references,
        generated_at=_as_str(run_ts) or io.utc_now_iso(),
        source_notice=_as_str(payload.get("notice")),
    )

    # 1) 术语：索引 → 链闭包 → 单遍替换 → 残留 → 近似候选
    variant_map, conflicts = build_variant_index(terms)
    resolved, chains, cycles = resolve_variant_chains(variant_map)
    bundle.variant_conflicts = conflicts
    bundle.variant_chains = chains
    bundle.variant_cycles = cycles
    bundle.variant_map = resolved

    replacements: dict[str, int] = {}
    residuals: dict[str, list[str]] = {}
    unified_sections: list[Section] = []
    for section in sections:
        unified, counts, _total = canonicalize_text(section.body, resolved)
        for canonical, count in counts.items():
            replacements[canonical] = replacements.get(canonical, 0) + count
        residuals[section.id] = residual_variants(unified, resolved)
        unified_sections.append(Section(
            id=section.id, title=section.title, body=unified,
            order=section.order, source=section.source))
    bundle.sections = unified_sections
    bundle.replacements = replacements
    bundle.residuals = {k: v for k, v in residuals.items() if v}
    declared_forms: list[str] = []
    for term in terms:
        declared_forms.extend(term.surface_forms())
    near: list[dict[str, Any]] = []
    for section in unified_sections:
        near.extend(candidate_near_variants(
            section.body, declared_forms, threshold=similarity, limit=limit))
    deduped: dict[str, float] = {}
    for item in near:
        surface = _as_str(item.get("surface"))
        score = _as_float(item.get("similarity"), 0.0)
        if surface and (surface not in deduped or score > deduped[surface]):
            deduped[surface] = score
    bundle.near_variants = [
        {"surface": surface, "similarity": round(score, 6)}
        for surface, score in sorted(deduped.items(),
                                     key=lambda kv: (-kv[1], kv[0]))[:limit]
    ]

    # 2) 符号使用统计（在术语统一后的正文上计数）
    usage, _undefined = symbol_usage_matrix(unified_sections, symbols)
    bundle.symbol_usage = usage

    # 3) 图/表编号：按阅读顺序统一，再改写正文
    bodies = [section.body for section in unified_sections]
    figure_numbering = assign_numbering(
        bodies, figures, kind="figure",
        prefix=_as_str(numbering_config["figure_prefix"]))
    table_numbering = assign_numbering(
        bodies, tables, kind="table",
        prefix=_as_str(numbering_config["table_prefix"]))

    rewritten_sections: list[Section] = []
    figure_rewrites = 0
    table_rewrites = 0
    for section in unified_sections:
        body, fig_hits = rewrite_numbering_labels(
            section.body, FIGURE_REF_PATTERN, figure_numbering)
        figure_rewrites += fig_hits
        body, tab_hits = rewrite_numbering_labels(
            body, TABLE_REF_PATTERN, table_numbering)
        table_rewrites += tab_hits
        rewritten_sections.append(Section(
            id=section.id, title=section.title, body=body,
            order=section.order, source=section.source))
    bundle.figure_numbering = figure_numbering
    bundle.table_numbering = table_numbering

    # 4) 引用解析与正文改写
    citations = resolve_citations(
        [section.body for section in rewritten_sections],
        references, declared_keys)
    known_keys = [reference.key for reference in references]
    final_sections: list[Section] = []
    citation_rewrites = 0
    for section in rewritten_sections:
        body, hits = rewrite_citations(section.body, citations.numbers,
                                      known_keys)
        citation_rewrites += hits
        final_sections.append(Section(
            id=section.id, title=section.title, body=body,
            order=section.order, source=section.source))
    bundle.sections = final_sections
    bundle.citations = citations

    # 5) 上游扫描（可选，缺失如实记录）
    upstream_state = dict(upstream or {})
    scans: list[dict[str, Any]] = []
    for label, text in sorted(
            _as_mapping(upstream_state.get("documents")).items()):
        scan = scan_upstream_text(_as_str(text), bundle)
        scan["label"] = label
        scans.append(scan)
    upstream_state["scans"] = scans
    bundle.upstream = upstream_state

    # 6) 问题清单、统计、指纹
    bundle.issues = build_issues(bundle)
    stats = compute_stats(bundle)
    stats["figure_rewrite_total"] = figure_rewrites
    stats["table_rewrite_total"] = table_rewrites
    stats["citation_rewrite_total"] = citation_rewrites
    bundle.stats = stats
    bundle.fingerprint = bundle_fingerprint(bundle)
    return bundle


# ---------------------------------------------------------------------------
# 10. 纯标准库 PDF 1.4 写入器（Catalog/Pages/Page/Contents/Font + xref）
# ---------------------------------------------------------------------------


def ascii_transliterate(text: Any) -> str:
    """把非 ASCII 字符确定性转写为 ``[U+XXXX]``，可逆、等长可校验。"""
    out: list[str] = []
    for char in _as_str(text):
        code = ord(char)
        if 0x20 <= code <= 0x7E:
            out.append(char)
        elif code <= 0xFFFF:
            out.append(f"[U+{code:04X}]")
        else:
            out.append(f"[U+{code:08X}]")
    return "".join(out)


def ascii_restore(text: Any) -> str:
    """ascii_transliterate 的逆运算（自测用于往返一致断言）。"""
    return UNICODE_TAG_PATTERN.sub(
        lambda m: chr(int(m.group(1), 16)), _as_str(text))


def pdf_escape(text: Any) -> str:
    """把文本转成 PDF 串内容：转义 ``(`` ``)`` ``\\``，非 ASCII 用可逆标记。"""
    out: list[str] = []
    for char in _as_str(text):
        code = ord(char)
        if char == "\\":
            out.append("\\\\")
        elif char == "(":
            out.append("\\(")
        elif char == ")":
            out.append("\\)")
        elif 0x20 <= code <= 0x7E:
            out.append(char)
        elif code <= 0xFFFF:
            out.append(f"[U+{code:04X}]")
        else:
            out.append(f"[U+{code:08X}]")
    return "".join(out)


def _split_oversized(word: str, width: int) -> list[str]:
    """把超宽单词按字符安全切开，保证不在转义序列中间断开。"""
    pieces: list[str] = []
    current = ""
    for char in word:
        token = pdf_escape(char)
        if current and len(current) + len(token) > width:
            pieces.append(current)
            current = token
        else:
            current += token
    pieces.append(current)
    return pieces


def wrap_for_pdf(text: Any, width: int = PDF_LINE_WIDTH) -> list[str]:
    """按"词"折行，返回每行可直接放进 ``(...) Tj`` 的 ASCII 串。

    以空格为断点，保证 ``Figure 1`` 这类标签不会被劈成两行；单词本身超过
    行宽时才按字符硬切，切分点由 ``_split_oversized`` 保证不破坏 ``\\(`` 或
    ``[U+4E2D]`` 标记。
    """
    if width < 8:
        raise PDFBuildError(f"折行宽度过小：{width}")
    source = _as_str(text)
    if source == "":
        return [""]
    lines: list[str] = []
    current = ""
    for word in source.split(" "):
        token = pdf_escape(word)
        if len(token) > width:
            if current:
                lines.append(current)
                current = ""
            pieces = _split_oversized(word, width)
            lines.extend(pieces[:-1])
            current = pieces[-1]
            continue
        if not current:
            current = token
        elif len(current) + 1 + len(token) <= width:
            current = current + " " + token
        else:
            lines.append(current)
            current = token
    lines.append(current)
    return lines


def paginate_lines(lines: Sequence[str], per_page: int) -> list[list[str]]:
    """按每页行数切分物理行；空输入返回单页空行（PDF 不允许零页）。"""
    if per_page < 1:
        raise PDFBuildError(f"每页行数必须为正整数，收到 {per_page}")
    source = list(lines)
    if not source:
        return [[""]]
    return [source[index:index + per_page]
            for index in range(0, len(source), per_page)]


def build_content_stream(lines: Sequence[str], *, font_size: int,
                         leading: int, margin: int) -> bytes:
    """装配一页内容流：BT / Tf / TL / Td / (..) Tj / T* / ET。"""
    if font_size < 1 or leading < 1:
        raise PDFBuildError("字号与行距必须为正整数")
    top = PDF_PAGE_HEIGHT - margin
    parts: list[str] = ["BT", f"/F1 {font_size} Tf", f"{leading} TL",
                        f"{margin} {top} Td"]
    count = len(lines)
    for index, line in enumerate(lines):
        parts.append(f"({line}) Tj")
        if index < count - 1:
            parts.append("T*")
    parts.append("ET")
    return "\n".join(parts).encode("ascii")


def assemble_pdf(bodies: Mapping[int, bytes], total_objects: int, *,
                 root_id: int, info_id: int, page_count: int,
                 title: str, author: str,
                 physical_lines: int = 0) -> PDFDocument:
    """把对象体装配成完整 PDF 字节，写入前精确记录每个对象的字节偏移。

    字节布局：头 + 注释 + 逐对象 ``N 0 obj ... endobj`` + xref 表 +
    trailer(/Size /Root /Info) + startxref(指向 xref) + %%EOF。
    偏移在写入前用 ``len(buf)`` 记录，因此 xref 与实际字节位置必然一致；
    自测里有"故意写错偏移"的负例，证明校验不是恒真。
    """
    if total_objects < 4:
        raise PDFBuildError(f"对象数不足：{total_objects}")
    missing = [oid for oid in range(1, total_objects + 1)
               if oid not in bodies]
    if missing:
        raise PDFBuildError(f"对象体缺号：{missing}")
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
    trailer = (f"<< /Size {total_objects + 1} /Root {root_id} 0 R"
               f" /Info {info_id} 0 R >>\n")
    buf += trailer.encode("ascii")
    buf += b"startxref\n"
    buf += f"{xref_offset}\n".encode("ascii")
    buf += b"%%EOF\n"
    return PDFDocument(
        payload=bytes(buf), object_offsets=offsets, xref_offset=xref_offset,
        object_count=total_objects, size=total_objects + 1,
        root_id=root_id, info_id=info_id, page_count=page_count,
        title=title, author=author, physical_lines=physical_lines)


def build_pdf_document(logical_lines: Sequence[str], *, title: str,
                       author: str,
                       line_width: int = PDF_LINE_WIDTH,
                       lines_per_page: int = PDF_LINES_PER_PAGE,
                       font_size: int = PDF_FONT_SIZE,
                       leading: int = PDF_LEADING,
                       margin: int = PDF_MARGIN) -> PDFDocument:
    """从逻辑行生成完整合法 PDF 1.4 文档（折行 → 分页 → 对象 → 装配）。"""
    if not logical_lines:
        raise PDFBuildError("正文逻辑行为空，拒绝生成空壳 PDF")
    physical: list[str] = []
    for logical in logical_lines:
        physical.extend(wrap_for_pdf(logical, line_width))
    pages = paginate_lines(physical, lines_per_page)
    page_count = len(pages)
    catalog_id, pages_id, font_id = 1, 2, 3
    page_ids = [4 + index for index in range(page_count)]
    content_ids = [4 + page_count + index for index in range(page_count)]
    info_id = 4 + 2 * page_count
    total_objects = 4 + 2 * page_count

    bodies: dict[int, bytes] = {}
    bodies[catalog_id] = PDF_CATALOG_BODY
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    bodies[pages_id] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>"
    ).encode("ascii")
    bodies[font_id] = PDF_FONT_BODY
    for index, page_id in enumerate(page_ids):
        content_id = content_ids[index]
        bodies[page_id] = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PDF_PAGE_WIDTH} {PDF_PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        stream = build_content_stream(pages[index], font_size=font_size,
                                      leading=leading, margin=margin)
        bodies[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream + b"\nendstream")
    bodies[info_id] = (
        f"<< /Title ({pdf_escape(title)}) /Author ({pdf_escape(author)}) "
        f"/Producer (PureStdlibPDFWriter-1.4) /Creator (Step082) >>"
    ).encode("ascii")
    return assemble_pdf(bodies, total_objects, root_id=catalog_id,
                        info_id=info_id, page_count=page_count,
                        title=title, author=author,
                        physical_lines=len(physical))


def parse_xref(payload: bytes) -> tuple[int, dict[int, int]]:
    """解析 startxref 与 xref 表，返回 (xref 偏移, {对象号: 偏移})。

    解析失败（startxref 不指向 ``xref``、表项格式损坏）时返回 (偏移, {})，
    由调用方判为不合法，而不是"看作通过"。
    """
    offsets: dict[int, int] = {}
    match = STARTXREF_PATTERN.search(payload)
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
    """字节级校验 PDF 合法性：头、xref 偏移、逐对象偏移、/Size、页数、EOF。"""
    result: dict[str, Any] = {
        "header_ok": payload.startswith(b"%PDF-1.4"),
        "comment_ok": PDF_COMMENT in payload,
        "eof_ok": payload.rstrip(b"\r\n \t").endswith(b"%%EOF"),
        "xref_keyword_present": b"\nxref\n" in payload,
        "trailer_present": b"trailer\n" in payload,
        "startxref_present": b"startxref\n" in payload,
        "catalog_present": b"/Type /Catalog" in payload,
        "pages_present": b"/Type /Pages" in payload,
        "font_present": b"/BaseFont /Helvetica" in payload,
        "stream_present": b"stream\n" in payload and b"endstream" in payload,
        "ascii_decodable": False,
        "startxref_value": -1,
        "xref_offset_matches": False,
        "object_offsets": {},
        "declared_size": -1,
        "trailer_size": -1,
        "size_matches": False,
        "all_offsets_match": False,
        "page_objects": len(PAGE_OBJ_PATTERN.findall(payload)),
        "declared_page_count": -1,
        "page_count_matches": False,
    }
    try:
        payload.decode("ascii")
        result["ascii_decodable"] = True
    except UnicodeDecodeError:
        result["ascii_decodable"] = False

    start, offsets = parse_xref(payload)
    result["startxref_value"] = start
    result["xref_offset_matches"] = (
        0 <= start < len(payload) and payload[start:start + 4] == b"xref")
    result["object_offsets"] = {str(key): value
                                for key, value in sorted(offsets.items())}
    if offsets:
        all_match = True
        for oid, offset in sorted(offsets.items()):
            marker = f"{oid} 0 obj".encode("ascii")
            if not (0 <= offset < len(payload)
                    and payload[offset:offset + len(marker)] == marker):
                all_match = False
                break
        result["all_offsets_match"] = all_match
        result["declared_size"] = max(offsets) + 1
    size_match = SIZE_PATTERN.search(payload)
    if size_match:
        result["trailer_size"] = int(size_match.group(1))
        result["size_matches"] = (result["declared_size"]
                                  == result["trailer_size"])
    count_match = COUNT_PATTERN.search(payload)
    if count_match:
        result["declared_page_count"] = int(count_match.group(1))
        result["page_count_matches"] = (
            result["declared_page_count"] == result["page_objects"]
            and result["page_objects"] >= 1)

    required = ("header_ok", "comment_ok", "eof_ok", "xref_keyword_present",
                "trailer_present", "startxref_present", "catalog_present",
                "pages_present", "font_present", "stream_present",
                "ascii_decodable", "xref_offset_matches", "all_offsets_match",
                "size_matches", "page_count_matches")
    result["all_ok"] = all(bool(result[key]) for key in required)
    return result


def extract_pdf_text(payload: bytes) -> list[str]:
    """从内容流的 ``(...) Tj`` 里按顺序取回文本行（用于内容级断言）。"""
    lines: list[str] = []
    for match in TJ_PATTERN.finditer(payload):
        raw = match.group(1)
        lines.append(raw.decode("ascii", "replace")
                     .replace("\\(", "(").replace("\\)", ")")
                     .replace("\\\\", "\\"))
    return lines


def pdf_layout_record(document: PDFDocument,
                      validation: Mapping[str, Any]) -> dict[str, Any]:
    """生成 PDF 布局记录（对象偏移、xref 偏移、校验明细），供人工复核。"""
    return {
        "byte_length": document.byte_length,
        "physical_lines": document.physical_lines,
        "page_count": document.page_count,
        "object_count": document.object_count,
        "size": document.size,
        "root_id": document.root_id,
        "info_id": document.info_id,
        "xref_offset": document.xref_offset,
        "object_offsets": {str(key): value for key, value in
                           sorted(document.object_offsets.items())},
        "title": document.title,
        "author": document.author,
        "validation": dict(validation),
        "statement": ("PDF 由纯标准库装配；非 ASCII 正文以可逆 [U+XXXX] "
                      "转写进内容流，完整中文全文见同名 .md；xref 偏移"
                      "由写入前字节长度精确计算并可被 parse_xref 复算。"),
    }


# ---------------------------------------------------------------------------
# 11. 全文渲染（Markdown 全文 / CSV 明细 / PDF 逻辑行）
# ---------------------------------------------------------------------------


def issue_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """问题清单行（CSV）。"""
    return [{"severity": issue.severity, "code": issue.code,
             "subject": issue.subject, "detail": issue.detail,
             "evidence": issue.evidence} for issue in bundle.issues]


def term_conflict_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """术语冲突/残留/近似变体表（CSV）。"""
    rows: list[dict[str, Any]] = []
    for conflict in bundle.variant_conflicts:
        rows.append({
            "canonical": " / ".join(conflict.get("canonicals") or []),
            "kind": "multi_canonical",
            "surface": _as_str(conflict.get("variant")),
            "detail": "同一变体被登记到多个规范形",
            "severity": SEVERITY_ERROR,
        })
    for cycle in bundle.variant_cycles:
        rows.append({
            "canonical": _as_str((cycle.get("path") or [""])[-1]),
            "kind": "chain_cycle",
            "surface": _as_str(cycle.get("variant")),
            "detail": "变体链成环：" + " → ".join(cycle.get("path") or []),
            "severity": SEVERITY_ERROR,
        })
    for section_id, variants in sorted(bundle.residuals.items()):
        for variant in variants:
            rows.append({
                "canonical": bundle.variant_map.get(variant, ""),
                "kind": "residual",
                "surface": variant,
                "detail": f"章节 {section_id} 统一后仍残留",
                "severity": SEVERITY_ERROR,
            })
    for candidate in bundle.near_variants:
        rows.append({
            "canonical": "",
            "kind": "near_candidate",
            "surface": _as_str(candidate.get("surface")),
            "detail": f"相似度 {candidate.get('similarity')}",
            "severity": SEVERITY_WARNING,
        })
    return rows


def symbol_rows(bundle: IntegrationBundle) -> list[dict[str, Any]]:
    """符号使用统计（CSV）。"""
    rows: list[dict[str, Any]] = []
    for entry in bundle.symbol_usage:
        rows.append({
            "symbol": _as_str(entry.get("symbol")),
            "meaning": _as_str(entry.get("meaning")),
            "unit": _as_str(entry.get("unit")),
            "scope": _as_str(entry.get("scope")),
            "occurrences": int(entry.get("occurrences") or 0),
            "section_count": len(entry.get("per_section") or {}),
            "defined": bool(entry.get("defined")),
            "used": bool(entry.get("used")),
        })
    return rows


def render_term_table(bundle: IntegrationBundle) -> str:
    """术语表 markdown 表格。"""
    rows = []
    for term in bundle.terms:
        rows.append([term.canonical, "、".join(term.variants) or "（无）",
                     term.definition or "（未提供定义）",
                     "、".join(term.scope) or "全局"])
    return io.markdown_table(["规范形", "已登记变体", "定义", "适用范围"], rows)


def render_symbol_table(bundle: IntegrationBundle) -> str:
    """符号表 markdown 表格（含使用次数，来自真实计数）。"""
    usage = {_as_str(row.get("symbol")): row for row in bundle.symbol_usage}
    rows = []
    for entry in bundle.symbols:
        record = usage.get(entry.symbol, {})
        rows.append([entry.symbol, entry.meaning, entry.unit or "—",
                     entry.scope or "全局",
                     int(record.get("occurrences") or 0)])
    return io.markdown_table(
        ["符号", "含义", "单位", "适用范围", "正文出现次数"], rows)


def render_figure_table(bundle: IntegrationBundle) -> str:
    """图清单 markdown 表格（统一编号 ↔ 原编号）。"""
    numbering = bundle.figure_numbering
    rows = []
    for item in bundle.figures:
        declared = item.declared_number
        if declared is None:
            declared = label_number(item.id, FIGURE_REF_PATTERN)
        unified = numbering.mapping.get(str(declared)) \
            if declared is not None else None
        rows.append([numbering.unified_label(unified) if unified else "（未编号）",
                     item.id, item.caption, item.section_id or "—",
                     "否" if item.id in numbering.unreferenced else "是"])
    if not rows:
        return "本文档未声明图。\n"
    return io.markdown_table(
        ["统一编号", "原标识", "题注", "所属章节", "正文引用"], rows)


def render_table_table(bundle: IntegrationBundle) -> str:
    """表清单 markdown 表格（统一编号 ↔ 原编号）。"""
    numbering = bundle.table_numbering
    rows = []
    for item in bundle.tables:
        declared = item.declared_number
        if declared is None:
            declared = label_number(item.id, TABLE_REF_PATTERN)
        unified = numbering.mapping.get(str(declared)) \
            if declared is not None else None
        rows.append([numbering.unified_label(unified) if unified else "（未编号）",
                     item.id, item.caption, item.section_id or "—",
                     "否" if item.id in numbering.unreferenced else "是"])
    if not rows:
        return "本文档未声明表。\n"
    return io.markdown_table(
        ["统一编号", "原标识", "题注", "所属章节", "正文引用"], rows)


def render_reference_table(bundle: IntegrationBundle) -> str:
    """参考文献表（按引用顺序编号）。"""
    rows = []
    for row in reference_rows(bundle):
        rows.append([row["number"], f"`{row['key']}`",
                     row["title"] or "（题名未提供）",
                     row["doi"] or "（无 DOI）",
                     "是" if row["cited"] else "否（未被引用）"])
    if not rows:
        return "本文档未提供参考文献。\n"
    return io.markdown_table(
        ["编号", "引用键", "题名", "DOI", "被正文引用"], rows)


def render_issue_table(bundle: IntegrationBundle) -> str:
    """问题清单 markdown 表格。"""
    if not bundle.issues:
        return "本次整合未发现问题。\n"
    rows = [[issue.severity, issue.code, issue.subject, issue.detail]
            for issue in bundle.issues]
    return io.markdown_table(["严重度", "代码", "对象", "说明"], rows)


def render_body(bundle: IntegrationBundle) -> str:
    """正文：逐章节按统一后的文本原样写出（不改写内容）。"""
    chunks: list[str] = []
    for index, section in enumerate(bundle.sections, 1):
        chunks.append(f"### 4.{index} {section.title}\n")
        chunks.append(f"> 章节标识：`{section.id}` · 顺序 {section.order}\n")
        chunks.append(section.body.strip() + "\n")
        tables = [item for item in bundle.tables
                  if item.section_id == section.id]
        for item in tables:
            declared = item.declared_number
            if declared is None:
                declared = label_number(item.id, TABLE_REF_PATTERN)
            unified = bundle.table_numbering.mapping.get(str(declared)) \
                if declared is not None else None
            label = (bundle.table_numbering.unified_label(unified)
                     if unified else item.id)
            chunks.append(f"**{label}** {item.caption}\n")
            if item.headers:
                rows = [list(item.headers)] + [list(row) for row in item.rows]
                header = rows[0]
                body_rows = rows[1:]
                chunks.append(io.markdown_table(header, body_rows))
    return "\n".join(chunks)


def render_markdown(bundle: IntegrationBundle, ctx: Any | None = None) -> str:
    """装配中文全文 Markdown（10 个固定章节，供人工复核与 diff）。"""
    statistics = bundle.stats
    lines: list[str] = []
    title = _as_str(bundle.manuscript.get("title")) or "全文初稿（整合稿）"
    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"> 步骤 {STEP_NUM:03d} · {SLUG} · 全文初稿（整合稿）")
    lines.append(f"> 版本 {_as_str(bundle.manuscript.get('version')) or '未标注'}"
                 f" · 生成时间(UTC) {bundle.generated_at}")
    lines.append(f"> 输入来源标记：{bundle.source_notice or '未标注'}")
    lines.append("")
    lines.append("本文档由程序按输入结构装配：术语按术语表统一、符号按符号表"
                 "计数核对、图/表按正文首现顺序统一编号、引用键按参考文献表"
                 "解析为数值引用。程序不改写研究内容，所有判断以问题清单为准。")
    lines.append("")

    lines.append(f"## 1. {DOC_SECTIONS[0]}")
    lines.append("")
    origin_rows = []
    for origin in getattr(ctx, "data_origins", []) or []:
        origin_rows.append([_as_str(origin.get("name")),
                            _as_str(origin.get("path")),
                            _as_str(origin.get("origin")),
                            _as_str(origin.get("sha256"))[:16] + "…"])
    if origin_rows:
        lines.append(io.markdown_table(["输入", "路径", "来源", "SHA-256(前16位)"],
                                      origin_rows))
    else:
        lines.append("本次执行未登记数据血缘（通常为直接调用整合函数）。")
        lines.append("")
    lines.append(io.markdown_table(
        ["指标", "值"],
        [["章节数", statistics.get("section_count")],
         ["正文字符数", statistics.get("body_chars")],
         ["术语条目数", statistics.get("term_count")],
         ["登记变体数", statistics.get("variant_count")],
         ["术语替换次数", statistics.get("replacement_total")],
         ["残留变体数", statistics.get("residual_variant_total")],
         ["符号条目数", statistics.get("symbol_count")],
         ["图声明数", statistics.get("figure_count")],
         ["表声明数", statistics.get("table_count")],
         ["引用键数", statistics.get("citation_count")],
         ["参考文献数", statistics.get("reference_count")],
         ["问题数（error/warning/info）",
          f"{statistics.get('error_total')}/"
          f"{statistics.get('warning_total')}/"
          f"{statistics.get('info_total')}"]]))
    lines.append("")

    lines.append(f"## 2. {DOC_SECTIONS[1]}")
    lines.append("")
    lines.append(render_term_table(bundle))
    if bundle.replacements:
        lines.append("")
        lines.append("替换统计（按规范形）：")
        lines.append("")
        lines.append(io.markdown_table(
            ["规范形", "替换次数"],
            [[key, value] for key, value in sorted(bundle.replacements.items())]))
    lines.append("")

    lines.append(f"## 3. {DOC_SECTIONS[2]}")
    lines.append("")
    lines.append(render_symbol_table(bundle))
    lines.append("")

    lines.append(f"## 4. {DOC_SECTIONS[3]}")
    lines.append("")
    lines.append(render_body(bundle))

    lines.append(f"## 5. {DOC_SECTIONS[4]}")
    lines.append("")
    lines.append(render_figure_table(bundle))
    lines.append("")

    lines.append(f"## 6. {DOC_SECTIONS[5]}")
    lines.append("")
    lines.append(render_table_table(bundle))
    lines.append("")

    lines.append(f"## 7. {DOC_SECTIONS[6]}")
    lines.append("")
    lines.append(render_reference_table(bundle))
    lines.append("")

    lines.append(f"## 8. {DOC_SECTIONS[7]}")
    lines.append("")
    lines.append(render_issue_table(bundle))
    lines.append("")

    lines.append(f"## 9. {DOC_SECTIONS[8]}")
    lines.append("")
    upstream_sources = bundle.upstream.get("sources") or []
    if upstream_sources:
        lines.append(io.markdown_table(
            ["上游步骤", "名称", "可用", "字符数", "SHA-256(前16位)", "说明"],
            [[_as_str(item.get("step")), _as_str(item.get("label")),
              "是" if item.get("available") else "否",
              item.get("chars", 0),
              (_as_str(item.get("sha256"))[:16] + "…")
              if item.get("sha256") else "",
              _as_str(item.get("reason"))]
             for item in upstream_sources]))
    else:
        lines.append("本次执行未请求上游产物（可选输入，缺失不影响整合）。")
        lines.append("")
    lines.append("")

    lines.append(f"## 10. {DOC_SECTIONS[9]}")
    lines.append("")
    lines.append(f"- 整合指纹（SHA-256）：`{bundle.fingerprint}`")
    lines.append(f"- 图编号连续：{bundle.figure_numbering.ok}")
    lines.append(f"- 表编号连续：{bundle.table_numbering.ok}")
    lines.append(f"- 未解析引用键：{bundle.citations.unresolved or '无'}")
    lines.append("- 复现命令：`python -m research_agent run 082 --selftest`")
    lines.append("")
    return "\n".join(lines)


def document_lines(bundle: IntegrationBundle) -> list[str]:
    """PDF 逻辑行：全文照写（中文在 PDF 内做可逆 ASCII 转写）。"""
    lines: list[str] = []
    title = _as_str(bundle.manuscript.get("title")) or "Full draft (integrated)"
    lines.append(f"{STEP_NUM:03d} FULL DRAFT (integrated)")
    lines.append(f"Title: {title}")
    lines.append(f"Version: {_as_str(bundle.manuscript.get('version')) or 'unspecified'}")
    lines.append(f"Generated (UTC): {bundle.generated_at}")
    lines.append(f"Input notice: {bundle.source_notice or 'unspecified'}")
    lines.append(f"Fingerprint: {bundle.fingerprint}")
    lines.append("")
    lines.append("1. TERM TABLE (canonical / variants / definition)")
    for term in bundle.terms:
        lines.append(f"  - {term.canonical} <= "
                     f"{', '.join(term.variants) or '(none)'} | "
                     f"{term.definition or '(no definition)'}")
    lines.append("")
    lines.append("2. SYMBOL TABLE (symbol / meaning / occurrences)")
    usage = {_as_str(row.get("symbol")): row for row in bundle.symbol_usage}
    for entry in bundle.symbols:
        record = usage.get(entry.symbol, {})
        lines.append(f"  - {entry.symbol} | {entry.meaning} | "
                     f"occurrences={int(record.get('occurrences') or 0)}")
    lines.append("")
    lines.append("3. SECTIONS (integrated text)")
    for index, section in enumerate(bundle.sections, 1):
        lines.append(f"3.{index} [{section.id}] {section.title}")
        for raw in section.body.splitlines():
            lines.append(raw if raw.strip() else "")
        for item in bundle.tables:
            if item.section_id != section.id:
                continue
            declared = item.declared_number
            if declared is None:
                declared = label_number(item.id, TABLE_REF_PATTERN)
            unified = bundle.table_numbering.mapping.get(str(declared)) \
                if declared is not None else None
            label = (bundle.table_numbering.unified_label(unified)
                     if unified else item.id)
            lines.append(f"{label}: {item.caption}")
            if item.headers:
                lines.append(" | ".join(item.headers))
            for row in item.rows:
                lines.append(" | ".join(row))
        lines.append("")
    lines.append("4. FIGURES (unified numbering)")
    for item in bundle.figures:
        declared = item.declared_number
        if declared is None:
            declared = label_number(item.id, FIGURE_REF_PATTERN)
        unified = bundle.figure_numbering.mapping.get(str(declared)) \
            if declared is not None else None
        label = (bundle.figure_numbering.unified_label(unified)
                 if unified else item.id)
        lines.append(f"{label}: {item.caption} (source {item.id})")
    lines.append("")
    lines.append("5. TABLES (unified numbering)")
    for item in bundle.tables:
        declared = item.declared_number
        if declared is None:
            declared = label_number(item.id, TABLE_REF_PATTERN)
        unified = bundle.table_numbering.mapping.get(str(declared)) \
            if declared is not None else None
        label = (bundle.table_numbering.unified_label(unified)
                 if unified else item.id)
        lines.append(f"{label}: {item.caption} (source {item.id})")
    lines.append("")
    lines.append("6. REFERENCES (cited order)")
    for row in reference_rows(bundle):
        lines.append(f"[{row['number']}] {row['key']} | "
                     f"{row['title'] or '(no title)'} | "
                     f"{row['doi'] or '(no doi)'}")
    lines.append("")
    lines.append("7. ISSUES (severity / code / subject)")
    if bundle.issues:
        for issue in bundle.issues:
            lines.append(f"{issue.severity} | {issue.code} | {issue.subject} | "
                         f"{issue.detail}")
    else:
        lines.append("none")
    lines.append("")
    lines.append("8. STATISTICS")
    for key, value in sorted(bundle.stats.items()):
        if isinstance(value, (dict, list)):
            continue
        lines.append(f"{key} = {value}")
    return lines


def render_bundle_payload(bundle: IntegrationBundle,
                          ctx: Any | None = None) -> dict[str, Any]:
    """结构化整合结果（落 JSON），含可复算的指纹载荷与数据血缘。"""
    payload = bundle.to_dict()
    payload["fingerprint_payload"] = fingerprint_payload(bundle)
    payload["step"] = f"{STEP_NUM:03d}"
    payload["slug"] = SLUG
    payload["acceptance_criteria"] = spec_of(STEP_NUM).acceptance
    payload["data_origins"] = list(
        getattr(ctx, "data_origins", []) or []) if ctx is not None else []
    return payload


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """内嵌自测记录。"""
    total = len(cases)
    passed = sum(1 for case in cases if case.get("passed"))
    return {"step": f"{STEP_NUM:03d}", "total": total, "passed": passed,
            "failed": total - passed,
            "all_passed": total > 0 and passed == total,
            "cases": [dict(case) for case in cases],
            "generated_at": io.utc_now_iso()}


def render_verification_payload(bundle: IntegrationBundle,
                                ctx: Any | None,
                                artifact_hashes: Mapping[str, str],
                                validation: Mapping[str, Any]
                                ) -> dict[str, Any]:
    """核验记录：统计、PDF 校验、产物哈希、问题计数（不含自证结论）。"""
    return {
        "step": f"{STEP_NUM:03d}",
        "slug": SLUG,
        "mode": getattr(ctx, "mode", "unknown") if ctx is not None else "unknown",
        "generated_at": io.utc_now_iso(),
        "stats": dict(bundle.stats),
        "fingerprint": bundle.fingerprint,
        "pdf_validation": dict(validation),
        "issues_by_severity": {
            SEVERITY_ERROR: len(bundle.issues_by_severity(SEVERITY_ERROR)),
            SEVERITY_WARNING: len(bundle.issues_by_severity(SEVERITY_WARNING)),
            SEVERITY_INFO: len(bundle.issues_by_severity(SEVERITY_INFO)),
        },
        "artifact_sha256": {str(k): str(v) for k, v in
                            sorted(artifact_hashes.items())},
    }


# ---------------------------------------------------------------------------
# 12. 输入装载与上游（可选）采集
# ---------------------------------------------------------------------------


def load_payload(ctx: Any) -> dict[str, Any]:
    """从框架读取 082 输入材料；缺输入由 require_input 抛 EvidenceError。"""
    data = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(data, Mapping):
        raise DraftSchemaError(
            f"输入 {INPUT_NAME} 必须是 JSON 对象，收到 {type(data).__name__}")
    return dict(data)


def collect_upstream(ctx: Any) -> dict[str, Any]:
    """可选读取 67/76/77/81 产物文本；缺失记录原因，不伪造内容。"""
    state: dict[str, Any] = {"available": False, "sources": [],
                             "documents": {}}
    for num, label in UPSTREAM_STEPS:
        entry: dict[str, Any] = {"step": f"{num:03d}", "label": label,
                                 "available": False, "chars": 0,
                                 "sha256": "", "reason": ""}
        view = ctx.upstream(num, optional=True)
        if view is None:
            entry["reason"] = "上游产物不存在（可选输入，按不可用记录）"
            state["sources"].append(entry)
            continue
        try:
            text = view.text()
        except MissingInputError as exc:
            entry["reason"] = f"上游产物不可读：{exc}"
            state["sources"].append(entry)
            continue
        except (OSError, ValueError) as exc:
            entry["reason"] = f"上游产物读取失败：{exc}"
            state["sources"].append(entry)
            continue
        entry["available"] = True
        entry["chars"] = len(text)
        entry["sha256"] = sha256_text(text)
        entry["reason"] = "已读取文本用于术语/引用漂移扫描"
        state["sources"].append(entry)
        state["documents"][label] = text
    state["available"] = bool(state["documents"])
    return state


# ---------------------------------------------------------------------------
# 13. 内嵌自测用夹具（合成材料，仅用于验证代码路径）
# ---------------------------------------------------------------------------


def _selftest_payload() -> dict[str, Any]:
    """构造自检输入：章节 + 术语表 + 符号表 + 图表清单 + 文献键表。"""
    return {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "manuscript": {"title": "合成自检稿：流程整合", "version": "v1",
                       "language": "zh"},
        "sections": [
            {"id": "abstract", "title": "摘要", "order": 1,
             "body": "本稿整合一条流程（合成自检材料）。显著性水平取 α，"
                     "阈值参数取 θ，两者均在方法中定义。"},
            {"id": "intro", "title": "引言", "order": 2,
             "body": "本文统一使用规范表述，早期稿件写作医学图像分割。"
                     "相关工作见 a2020，对照设置见 Fig1。"},
            {"id": "methods", "title": "方法", "order": 3,
             "body": "整体流程使用 DL 框架，输入特征记作 x_i。"
                     "结构见 Fig1，超参数见 Tab1，对照采用 baseline model。"},
            {"id": "results", "title": "结果", "order": 4,
             "body": "定量明细见 Tab2，曲线见 Fig2，口径与 b2021 对齐。"},
            {"id": "discussion", "title": "讨论", "order": 5,
             "body": "深度学习 (DL) 流程的取舍与 a2020 一致，θ 的取值影响稳定性。"},
            {"id": "limitations", "title": "局限", "order": 6,
             "body": "本稿只整合结构，未覆盖外部验证；早期稿件也写作影像分割。"
                     "相关限制见 b2021。"},
        ],
        "term_table": [
            {"canonical": "深度学习", "variants": ["DL", "深度学习 (DL)"],
             "definition": "多层表示学习方法的统称",
             "scope": ["methods", "discussion"]},
            {"canonical": "医学影像分割",
             "variants": ["医学图像分割", "影像分割"],
             "definition": "对医学影像逐像素归类", "scope": ["intro"]},
            {"canonical": "基线模型", "variants": ["baseline model"],
             "definition": "对照用的参照方法", "scope": ["methods"]},
        ],
        "symbol_table": [
            {"symbol": "α", "meaning": "显著性水平", "unit": "无量纲",
             "scope": "全局"},
            {"symbol": "θ", "meaning": "阈值参数", "unit": "无量纲",
             "scope": "methods"},
            {"symbol": "x_i", "meaning": "第 i 个样本特征", "unit": "无量纲",
             "scope": "methods"},
        ],
        "figures": [
            {"id": "Fig1", "caption": "流程结构示意（合成）",
             "section_id": "methods", "declared_number": 1},
            {"id": "Fig2", "caption": "口径对齐曲线（合成）",
             "section_id": "results", "declared_number": 2},
        ],
        "tables": [
            {"id": "Tab1", "caption": "超参数清单（合成）",
             "section_id": "methods", "declared_number": 1,
             "headers": ["参数", "取值"],
             "rows": [["θ", "由输入给定"], ["轮数", "由输入给定"]]},
            {"id": "Tab2", "caption": "结果口径（合成）",
             "section_id": "results", "declared_number": 2,
             "headers": ["指标", "来源"],
             "rows": [["分割一致性", "b2021 口径"]]},
        ],
        "citation_keys": ["a2020", "b2021"],
        "references": [
            {"key": "a2020", "title": "影像分割综述（合成）",
             "doi": "10.1000/seg2020", "year": 2020},
            {"key": "b2021", "title": "分割评测口径（合成）",
             "doi": "10.1000/eval2021", "year": 2021},
        ],
        "numbering": {"figure_prefix": "Figure", "table_prefix": "Table",
                      "start": 1},
    }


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
    try:
        func(*args, **kwargs)
    except exc_type:
        return {"name": f"raises_{exc_type.__name__}_{getattr(func, '__name__', 'call')}",
                "passed": True, "actual": exc_type.__name__,
                "expected": exc_type.__name__}
    except BaseException as exc:  # noqa: BLE001
        return {"name": f"raises_{exc_type.__name__}_{getattr(func, '__name__', 'call')}",
                "passed": False, "actual": type(exc).__name__,
                "expected": exc_type.__name__}
    return {"name": f"raises_{exc_type.__name__}_{getattr(func, '__name__', 'call')}",
            "passed": False, "actual": "no exception",
            "expected": exc_type.__name__}


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例：文本/术语/符号/编号/引用/整合/PDF 结构。"""
    cases: list[dict[str, Any]] = []
    spec = spec_of(STEP_NUM)

    # ---- 规格与常量 ----
    cases.append(_case("spec_slug_matches", spec.slug, SLUG))
    cases.append(_case("spec_artifact_matches", ARTIFACT_PDF,
                       spec.artifact_rel))
    cases.append(_case("pdf_header_constant", PDF_HEADER.decode("ascii"),
                       "%PDF-1.4\n"))

    # ---- 文本工具（含已知参考值） ----
    cases.append(_case("normalize_space_collapses", normalize_space("  a \n\t b "),
                       "a b"))
    cases.append(_case("fold_unicode_fullwidth", fold_unicode("ＡＢＣ１２３"),
                       "ABC123"))
    cases.append(_case("levenshtein_known_kitten", levenshtein("kitten", "sitting"),
                       3))
    cases.append(_case("levenshtein_empty_prefix", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_identical", levenshtein("深度学习", "深度学习"),
                       0))
    cases.append(_case("similarity_one_char_diff",
                       round(normalized_similarity("深度学习", "深度學习"), 6),
                       0.75))
    cases.append(_case("mean_of_values", round(mean_of([1.0, 2.0, 6.0]), 6), 3.0))
    cases.append(_case("dense_numbers_true", dense_numbers([3, 1, 2]), True))
    cases.append(_case("dense_numbers_false", dense_numbers([1, 3]), False))

    # ---- 术语：索引 / 冲突 / 链 / 环 ----
    terms = [TermEntry("深度学习", ["DL", "深度学习 (DL)"]),
             TermEntry("医学影像分割", ["影像分割"])]
    mapping, conflicts = build_variant_index(terms)
    cases.append(_case("variant_index_maps_dl", mapping.get("DL"), "深度学习"))
    cases.append(_case("variant_index_no_conflict", conflicts, []))
    conflict_terms = [TermEntry("甲", ["X"]), TermEntry("乙", ["X"])]
    _mapping2, conflicts2 = build_variant_index(conflict_terms)
    cases.append(_case("variant_conflict_detected", len(conflicts2), 1))
    cases.append(_case("variant_conflict_canonicals",
                       sorted(conflicts2[0]["canonicals"]), ["乙", "甲"]))

    chain_map = {"DL": "深度学习网络", "深度学习网络": "深度学习"}
    resolved, chains, cycles = resolve_variant_chains(chain_map)
    cases.append(_case("chain_resolved_transitively",
                       resolved.get("DL"), "深度学习"))
    cases.append(_case("chain_recorded", len(chains), 1))
    cases.append(_case("chain_no_cycle", cycles, []))
    _resolved3, _chains3, cycles3 = resolve_variant_chains({"A": "B", "B": "A"})
    cases.append(_case("cycle_detected", len(cycles3), 1))

    # ---- 术语：替换 / 残留 / 近似 ----
    text_in = "深度学习 (DL) 与 DL 并列"
    unified, counts, total = canonicalize_text(
        text_in, {"DL": "深度学习", "深度学习 (DL)": "深度学习"})
    cases.append(_case("canonicalize_total", total, 2))
    cases.append(_case("canonicalize_no_surface_left", "DL" in unified, False))
    cases.append(_case("canonicalize_single_pass",
                       unified.count("深度学习"), 2))
    cases.append(_case("residual_detected_before",
                       residual_variants("我们使用 DL", {"DL": "深度学习"}),
                       ["DL"]))
    cases.append(_case("residual_cleared_after",
                       residual_variants(unified, {"DL": "深度学习"}),
                       []))
    cases.append(_case(
        "residual_masks_canonical_substring",
        residual_variants("深度学习", {"学习": "深度学习"}), []))
    near = candidate_near_variants("深度学习与深度學习并列",
                                   ["深度学习"], threshold=0.75, limit=8)
    cases.append(_case("near_variant_found",
                       [item["surface"] for item in near], ["深度學习"]))
    cases.append(_case("near_variant_similarity",
                       round(near[0]["similarity"], 6), 0.75))

    # ---- 符号 ----
    cases.append(_case("symbol_ascii_boundary",
                       count_symbol("x + xyz + x", "x"), 2))
    cases.append(_case("symbol_greek_literal",
                       count_symbol("α 与 α", "α"), 2))
    cases.append(_case("symbol_subscript",
                       count_symbol("x_i 与 x_i 与 x_j", "x_i"), 2))
    sym_rows, undefined = symbol_usage_matrix(
        [Section("s1", "t", "α 与 β 并列")],
        [SymbolEntry("α", "显著性水平")])
    cases.append(_case("symbol_undefined_detected", undefined, ["β"]))
    cases.append(_case("symbol_usage_count", sym_rows[0]["occurrences"], 1))
    cases.append(_case("symbol_defined_unused", symbol_defined_but_unused(sym_rows),
                       []))

    # ---- 编号 ----
    cases.append(_case("figure_numbers_reading_order",
                       numbers_in_text(["Fig2 ... Fig1"], FIGURE_REF_PATTERN)[0],
                       [2, 1]))
    numbering = assign_numbering(
        ["见 Fig2 与 Fig1"], [FigureItem("Fig1", "a", declared_number=1),
                              FigureItem("Fig2", "b", declared_number=2)],
        kind="figure", prefix="Figure")
    cases.append(_case("numbering_follows_first_appearance",
                       numbering.mapping, {"2": 1, "1": 2}))
    cases.append(_case("numbering_order_differs_flag",
                       numbering.order_differs, True))
    cases.append(_case("numbering_still_dense", numbering.ok, True))
    gap_result = assign_numbering(
        ["见 Fig1 与 Fig3"], [FigureItem("Fig1", "a", declared_number=1),
                              FigureItem("Fig3", "c", declared_number=3)],
        kind="figure", prefix="Figure")
    cases.append(_case("numbering_gap_detected", gap_result.gaps, [2]))
    cases.append(_case("numbering_gap_blocks_ok", gap_result.ok, False))
    dup_result = assign_numbering(
        ["见 Fig1"], [FigureItem("Fig1", "a", declared_number=1),
                      FigureItem("Fig1b", "b", declared_number=1)],
        kind="figure", prefix="Figure")
    cases.append(_case("numbering_duplicate_detected",
                       dup_result.duplicates, [1]))
    unresolved_result = assign_numbering(
        ["见 Fig5"], [FigureItem("Fig1", "a", declared_number=1)],
        kind="figure", prefix="Figure")
    cases.append(_case("numbering_unresolved_reference",
                       unresolved_result.unresolved, [5]))
    unref_result = assign_numbering(
        ["见 Fig1"], [FigureItem("Fig1", "a", declared_number=1),
                      FigureItem("Fig2", "b", declared_number=2)],
        kind="figure", prefix="Figure")
    cases.append(_case("numbering_unreferenced_listed",
                       unref_result.unreferenced, ["Fig2"]))
    rewritten, hits = rewrite_numbering_labels(
        "见图 2 与 Fig 3", FIGURE_REF_PATTERN,
        NumberingResult(kind="figure", prefix="Figure",
                        mapping={"2": 1, "3": 2}))
    cases.append(_case("numbering_rewrite_hits", hits, 2))
    cases.append(_case("numbering_rewrite_prefix",
                       rewritten, "见Figure 1 与 Figure 2"))
    table_result = assign_numbering(
        ["见 Tab1"], [TableItem("Tab1", "t", declared_number=1)],
        kind="table", prefix="Table")
    cases.append(_case("table_numbering_ok", table_result.ok, True))
    cases.append(_case("table_label_text", table_result.unified_label(1),
                       "Table 1"))

    # ---- 引用 ----
    group_keys = [key for _pos, key in extract_bracket_keys("[@a2020; @b2021]")]
    cases.append(_case("bracket_group_at_prefix", group_keys,
                       ["a2020", "b2021"]))
    comma_keys = [key for _pos, key in extract_bracket_keys("[a2020, b2021]")]
    cases.append(_case("bracket_group_comma", comma_keys, ["a2020", "b2021"]))
    refs = [ReferenceEntry("a2020", "甲", "10.1000/seg2020", 2020),
            ReferenceEntry("b2021", "乙", "10.1000/eval2021", 2021)]
    citation = resolve_citations(["见 a2020 与 b2021，另见 a2020"], refs)
    cases.append(_case("citation_order_dedup", citation.order,
                       ["a2020", "b2021"]))
    cases.append(_case("citation_numbers", citation.numbers,
                       {"a2020": 1, "b2021": 2}))
    cases.append(_case("citation_no_unresolved", citation.unresolved, []))
    cases.append(_case("citation_no_dangling", citation.dangling, []))
    missing = resolve_citations(["见 [@c2022]"], refs)
    cases.append(_case("citation_unresolved_key", missing.unresolved, ["c2022"]))
    # 无引用语法标记的裸键无法与正文词可靠区分，按设计不报未解析（记录该口径）
    cases.append(_case("citation_bare_unknown_not_flagged",
                       resolve_citations(["见 c2022"], refs).unresolved, []))
    dangling = resolve_citations(["见 a2020"], refs)
    cases.append(_case("citation_dangling_reference",
                       dangling.dangling, ["b2021"]))
    duplicated = resolve_citations(["见 a2020"],
                                   [refs[0], ReferenceEntry("a2020", "重复")])
    cases.append(_case("citation_duplicate_reference",
                       duplicated.duplicate_refs, ["a2020"]))
    cases.append(_case("doi_wellformed_true", doi_wellformed("10.1000/xyz"), True))
    cases.append(_case("doi_wellformed_false", doi_wellformed("11.1000/xyz"),
                       False))
    malformed = resolve_citations(
        ["见 a2020"], [ReferenceEntry("a2020", "甲", "abc/def")])
    cases.append(_case("doi_malformed_reported", malformed.malformed_doi,
                       ["a2020"]))
    bare_rewritten, bare_hits = rewrite_citations(
        "见 a2020 与 b2021", {"a2020": 1, "b2021": 2}, ["a2020", "b2021"])
    cases.append(_case("citation_bare_rewrite", bare_rewritten, "见 [1] 与 [2]"))
    cases.append(_case("citation_bare_hits", bare_hits, 2))
    group_rewritten, _gh = rewrite_citations(
        "[@a2020; @b2021]", {"a2020": 1, "b2021": 2}, ["a2020", "b2021"])
    cases.append(_case("citation_group_rewrite", group_rewritten, "[1, 2]"))

    # ---- 完整整合（合成夹具） ----
    payload = _selftest_payload()
    bundle = integrate(payload, config={"near_variant_similarity": 0.75,
                                        "near_variant_limit": 12},
                       run_ts="2026-01-01T00:00:00+00:00")
    cases.append(_case("integration_section_count", len(bundle.sections), 6))
    cases.append(_case("integration_replacements", bundle.stats["replacement_total"],
                       5))
    cases.append(_case("integration_residual_none", bundle.residuals, {}))
    cases.append(_case("integration_figure_ok", bundle.figure_numbering.ok, True))
    cases.append(_case("integration_table_ok", bundle.table_numbering.ok, True))
    cases.append(_case("integration_citation_unresolved_none",
                       bundle.citations.unresolved, []))
    cases.append(_case("integration_error_total", bundle.stats["error_total"], 0))
    cases.append(_case("integration_no_dangling",
                       bundle.citations.dangling, []))
    body_join = "\n".join(section.body for section in bundle.sections)
    cases.append(_case("integration_dl_removed",
                       "DL" in body_join.replace("深度学习", ""), False))
    cases.append(_case("integration_figure_label_rewritten",
                       "Figure 1" in body_join, True))
    cases.append(_case("integration_citation_numeric",
                       "[1]" in body_join, True))
    cases.append(_case("integration_fingerprint_stable",
                       integrate(payload, config={
                           "near_variant_similarity": 0.75,
                           "near_variant_limit": 12},
                           run_ts="2026-01-01T00:00:00+00:00").fingerprint,
                       bundle.fingerprint))
    variant_payload = json.loads(json.dumps(payload))
    variant_payload["sections"][2]["body"] = (
        "整体流程使用 DL 框架，输入特征记作 x_i。结构见 Fig1，"
        "超参数见 Tab1，对照采用 baseline model，另见补充说明。")
    cases.append(_case("fingerprint_changes_with_body",
                       integrate(variant_payload).fingerprint != bundle.fingerprint,
                       True))

    # ---- dataclass 往返一致 ----
    section = Section("x", "标题", "正文", 3, "input")
    cases.append(_case("section_roundtrip",
                       Section.from_dict(section.to_dict()).to_dict(),
                       section.to_dict()))
    term = TermEntry("规范", ["变体"], "定义", ["intro"])
    cases.append(_case("term_roundtrip",
                       TermEntry.from_dict(term.to_dict()).to_dict(),
                       term.to_dict()))
    issue = Issue("figure_number_gap", SEVERITY_ERROR, "figure:2", "缺号",
                  ARTIFACT_NUMBERING)
    cases.append(_case("issue_roundtrip",
                       Issue.from_dict(issue.to_dict()).to_dict(),
                       issue.to_dict()))
    table_item = TableItem("Tab1", "题注", "methods", 1, ["a", "b"],
                           [["1", "2"]])
    cases.append(_case("table_roundtrip",
                       TableItem.from_dict(table_item.to_dict()).to_dict(),
                       table_item.to_dict()))
    numbering_round = NumberingResult(kind="figure", prefix="Figure",
                                      declared=[1, 2], text_order=[2, 1],
                                      mapping={"1": 2, "2": 1}, ok=True)
    cases.append(_case("numbering_roundtrip",
                       NumberingResult.from_dict(
                           numbering_round.to_dict()).to_dict(),
                       numbering_round.to_dict()))
    bundle_round = IntegrationBundle.from_dict(bundle.to_dict()).to_dict()
    cases.append(_case("bundle_roundtrip_sections",
                       len(bundle_round["sections"]), len(bundle.sections)))
    cases.append(_case("bundle_roundtrip_fingerprint",
                       bundle_round["fingerprint"], bundle.fingerprint))

    # ---- PDF：转义 / 折行 / 结构 ----
    cases.append(_case("pdf_escape_parentheses", pdf_escape("a(b)c"), "a\\(b\\)c"))
    cases.append(_case("pdf_escape_backslash", pdf_escape("a\\b"), "a\\\\b"))
    cases.append(_case("transliterate_roundtrip",
                       ascii_restore(ascii_transliterate("深度学习 v1")),
                       "深度学习 v1"))
    wrapped = wrap_for_pdf("Figure 1: " + "x" * 200, width=40)
    cases.append(_case("wrap_width_respected",
                       all(len(line) <= 40 for line in wrapped), True))
    cases.append(_case("wrap_keeps_short_label",
                       wrap_for_pdf("Figure 1", width=40), ["Figure 1"]))
    cases.append(_raises(PDFBuildError, build_pdf_document, [], title="t",
                         author="a"))

    document = build_pdf_document(document_lines(bundle), title="合成自检稿",
                                  author="step082")
    validation = validate_pdf_bytes(document.payload)
    cases.append(_case("pdf_header_ok", validation["header_ok"], True))
    cases.append(_case("pdf_eof_ok", validation["eof_ok"], True))
    cases.append(_case("pdf_xref_offset_correct",
                       validation["xref_offset_matches"], True))
    cases.append(_case("pdf_all_object_offsets_correct",
                       validation["all_offsets_match"], True))
    cases.append(_case("pdf_size_matches", validation["size_matches"], True))
    cases.append(_case("pdf_page_count_matches",
                       validation["page_count_matches"], True))
    cases.append(_case("pdf_page_objects_equal",
                       validation["page_objects"], document.page_count))
    cases.append(_case("pdf_ascii_only", validation["ascii_decodable"], True))
    cases.append(_case("pdf_all_checks_ok", validation["all_ok"], True))
    cases.append(_case("pdf_layout_object_count",
                       len(document.object_offsets), document.object_count))
    extracted = "\n".join(extract_pdf_text(document.payload))
    cases.append(_case("pdf_text_has_figure_label", "Figure 1" in extracted, True))
    cases.append(_case("pdf_text_has_section_id", "[methods]" in extracted, True))
    corrupted = bytearray(document.payload)
    first_offset = document.object_offsets[1]
    corrupted[first_offset:first_offset + 2] = b"99"
    cases.append(_case("pdf_corrupt_offset_detected",
                       validate_pdf_bytes(bytes(corrupted))["all_offsets_match"],
                       False))
    cases.append(_case("pdf_corrupt_header_detected",
                       validate_pdf_bytes(b"NOT-A-PDF\n" + document.payload)[
                           "header_ok"], False))
    truncated = document.payload[:document.xref_offset]
    cases.append(_case("pdf_truncated_eof_detected",
                       validate_pdf_bytes(truncated)["eof_ok"], False))

    # ---- 渲染 ----
    markdown = render_markdown(bundle)
    cases.append(_case("markdown_has_all_sections",
                       all(f"## {index}. {title}" in markdown
                           for index, title in enumerate(DOC_SECTIONS, 1)),
                       True))
    cases.append(_case("markdown_has_body",
                       bundle.sections[2].body.strip() in markdown, True))
    cases.append(_case("markdown_has_term_table",
                       "已登记变体" in markdown, True))
    cases.append(_case("issue_rows_match", len(issue_rows(bundle)),
                       len(bundle.issues)))
    cases.append(_case("numbering_rows_count",
                       len(numbering_rows(bundle)),
                       len(bundle.figures) + len(bundle.tables)))
    return cases


# ---------------------------------------------------------------------------
# 14. Step 类：装载 → 计算 → 写产物 → 验收
# ---------------------------------------------------------------------------


class Step082(Step):
    SPEC_NUM = 82
    # 整合是确定性计算；"初稿是否可投"仍需研究者人工判断，程序不代替。
    requires_human = False
    description = ("全文初稿整合：术语统一（变体闭包 + 单遍替换 + 残留检测）、"
                   "符号核对、图表编号按首现顺序统一、引用键解析，产出合法 PDF")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.bundle: IntegrationBundle | None = None
        self.upstream: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.pdf_validation: dict[str, Any] = {}
        self.artifact_hashes: dict[str, str] = {}

    # ---------- 主流程 ----------
    def run(self) -> StepResult:
        self.ctx.event("load_input", name=INPUT_NAME)
        payload = load_payload(self.ctx)
        self.payload = payload
        self.config = effective_config(self.ctx, payload)
        upstream = collect_upstream(self.ctx)
        self.upstream = upstream
        self.bundle = integrate(payload, config=self.config, upstream=upstream,
                                run_ts=io.utc_now_iso())
        self.selftest_results = self_test()
        return self._write()

    def _write(self) -> StepResult:
        bundle = self.bundle
        if bundle is None:
            raise DraftSchemaError("整合结果未生成，拒绝写出空产物")
        store = self.store
        written: list[_Path] = []

        written.append(store.write_csv(ARTIFACT_ISSUES, issue_rows(bundle),
                                       ISSUE_FIELDS))
        written.append(store.write_csv(ARTIFACT_TERMS,
                                       term_conflict_rows(bundle),
                                       TERM_FIELDS))
        written.append(store.write_csv(ARTIFACT_SYMBOLS, symbol_rows(bundle),
                                       SYMBOL_FIELDS))
        written.append(store.write_csv(ARTIFACT_NUMBERING,
                                       numbering_rows(bundle),
                                       NUMBERING_FIELDS))
        written.append(store.write_csv(ARTIFACT_REFS, reference_rows(bundle),
                                       REFERENCE_FIELDS))
        written.append(store.write_json(
            ARTIFACT_STATE, render_bundle_payload(bundle, self.ctx)))

        markdown = render_markdown(bundle, self.ctx)
        written.append(store.write_text(ARTIFACT_MD, markdown))

        title = _as_str(bundle.manuscript.get("title")) or "full draft v1"
        author = _as_str(self.ctx.config_value("author", "")) or "research project"
        document = build_pdf_document(document_lines(bundle), title=title,
                                      author=author)
        validation = validate_pdf_bytes(document.payload)
        self.pdf_validation = validation
        written.append(store.write_bytes(ARTIFACT_PDF, document.payload))
        written.append(store.write_json(
            ARTIFACT_LAYOUT, pdf_layout_record(document, validation)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        hashes = {path.name: io.sha256_file(path) for path in written}
        self.artifact_hashes = dict(hashes)
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(bundle, self.ctx, hashes, validation)))

        stats = bundle.stats
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": stats.get("section_count", 0),
                "body_chars": stats.get("body_chars", 0),
                "term_count": stats.get("term_count", 0),
                "variant_count": stats.get("variant_count", 0),
                "replacement_total": stats.get("replacement_total", 0),
                "residual_variant_total":
                    stats.get("residual_variant_total", 0),
                "figure_count": stats.get("figure_count", 0),
                "table_count": stats.get("table_count", 0),
                "citation_count": stats.get("citation_count", 0),
                "reference_count": stats.get("reference_count", 0),
                "citation_unresolved_total":
                    stats.get("citation_unresolved_total", 0),
                "error_total": stats.get("error_total", 0),
                "warning_total": stats.get("warning_total", 0),
                "issue_total": stats.get("issue_total", 0),
                "pdf_pages": document.page_count,
                "pdf_bytes": document.byte_length,
                "pdf_all_ok": validation.get("all_ok", False),
                "fingerprint": bundle.fingerprint,
                "upstream_available": bool(
                    (bundle.upstream or {}).get("available")),
                "self_test_passed": sum(
                    1 for case in self.selftest_results if case["passed"]),
                "self_test_total": len(self.selftest_results),
            },
            note=("整合为确定性结构计算：术语/符号/编号/引用均由输入算出；"
                  "稿件是否可投由研究者人工判断"),
        )

    # ---------- 验收断言 ----------
    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()

    def _read_state(self) -> dict[str, Any]:
        """读回结构化整合结果；读不到返回空字典（后续断言自然失败）。"""
        try:
            data = self.store.read_json(ARTIFACT_STATE)
        except (FileNotFoundError, OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _read_text(self, name: str) -> str:
        try:
            return self.store.read_text(name)
        except (FileNotFoundError, OSError, UnicodeDecodeError):
            return ""

    def _checks(self) -> list[Check]:
        bundle = self.bundle
        if bundle is None:
            return [Check("integration_built", False,
                          "整合结果未生成，无法核对产物", ARTIFACT_STATE)]
        state = self._read_state()
        checks: list[Check] = []

        # 1. 章节正文逐条出现在 Markdown 全文产物中
        markdown = self._read_text(ARTIFACT_MD)
        sections = state.get("sections") or []
        bodies = [_as_str(item.get("body")).strip() for item in sections]
        present = sum(1 for body in bodies if body and body in markdown)
        checks.append(Check(
            name="sections_rendered_in_full_text",
            passed=(bool(sections) and present == len(sections)
                    and len(sections) == len(bundle.sections)),
            detail=(f"整合章节 {len(sections)} 个，正文逐条出现在全文中的 "
                    f"{present} 个"),
            evidence=ARTIFACT_MD))

        # 2. 术语一致：重算残留变体 + 冲突表无 error 行
        variant_map = _as_mapping(state.get("variant_map"))
        recalculated: list[str] = []
        for item in sections:
            body = _as_str(item.get("body"))
            recalculated.extend(residual_variants(body, variant_map))
        try:
            term_rows = io.read_csv(self.store.resolve(ARTIFACT_TERMS))
        except (FileNotFoundError, OSError, ValueError):
            term_rows = []
        hard_term_rows = [row for row in term_rows
                          if row.get("severity") == SEVERITY_ERROR]
        declared_variants = 0
        for term in (state.get("terms") or []):
            declared_variants += len([v for v in (term.get("variants") or [])
                                      if _as_str(v).strip()])
        checks.append(Check(
            name="term_table_consistent",
            passed=(not recalculated and not hard_term_rows
                    and len(variant_map) == declared_variants),
            detail=(f"重算残留变体 {sorted(set(recalculated)) or '无'}；"
                    f"术语冲突 error 行 {len(hard_term_rows)}；"
                    f"变体映射 {len(variant_map)} 条 / 输入声明 "
                    f"{declared_variants} 条"),
            evidence=ARTIFACT_TERMS))

        # 3. 术语替换可复算：用原始正文 + 产物里的变体映射重算替换次数
        replay_counts: dict[str, int] = {}
        for item in state.get("source_sections") or []:
            _out, counts, _n = canonicalize_text(
                _as_str(item.get("body")), variant_map)
            for canonical, count in counts.items():
                replay_counts[canonical] = replay_counts.get(canonical, 0) + count
        recorded_replacements = _as_mapping(state.get("replacements"))
        recorded: dict[str, int] = {}
        for key, value in recorded_replacements.items():
            recorded[str(key)] = int(_as_int_or_none(value) or 0)
        source_bodies = [item for item in (state.get("source_sections") or [])]
        unified_bodies = [_as_str(item.get("body")) for item in sections]
        replaced_total = sum(replay_counts.values())
        recorded_total = sum(recorded.values())
        checks.append(Check(
            name="term_replacement_recomputable",
            passed=(bool(source_bodies)
                    and len(source_bodies) == len(unified_bodies)
                    and replay_counts == recorded
                    and replaced_total == recorded_total
                    and all(canonical in "\n".join(unified_bodies)
                            for canonical in replay_counts)),
            detail=(f"原始正文 {len(source_bodies)} 段重算替换 "
                    f"{replaced_total} 次（记录 {recorded_total} 次），"
                    f"逐规范形计数一致={replay_counts == recorded}"),
            evidence=ARTIFACT_STATE))

        # 4. 符号核对：使用未定义集合与问题清单一致
        symbol_table = state.get("symbols") or []
        symbol_usage = state.get("symbol_usage") or []
        undefined_rows = sorted(_as_str(row.get("symbol"))
                                for row in symbol_usage
                                if not row.get("defined") and row.get("used"))
        issue_undefined = sorted(issue.subject for issue in bundle.issues
                                 if issue.code == "symbol_used_undefined")
        meanings: dict[str, set[str]] = {}
        for entry in symbol_table:
            meanings.setdefault(_as_str(entry.get("symbol")), set()).add(
                _as_str(entry.get("meaning")))
        duplicates = sorted(symbol for symbol, values in meanings.items()
                            if len(values) > 1)
        checks.append(Check(
            name="symbol_table_accounted",
            passed=(len(symbol_usage) == len(symbol_table) + len(undefined_rows)
                    and undefined_rows == issue_undefined
                    and not duplicates),
            detail=(f"符号定义 {len(symbol_table)} 个，使用明细 "
                    f"{len(symbol_usage)} 行，未定义使用 "
                    f"{undefined_rows or '无'}，同符号多义 {duplicates or '无'}"),
            evidence=ARTIFACT_SYMBOLS))

        # 5. 图编号：从正文重算统一标签，核对连续、可解析、无冲突
        body_join = "\n".join(_as_str(item.get("body")) for item in sections)
        figure_labels = sorted({int(match.group(1)) for match in
                                re.finditer(r"Figure\s+0*(\d{1,3})",
                                            body_join)})
        figure_state = _as_mapping(state.get("figure_numbering"))
        figure_mapping = _as_mapping(figure_state.get("mapping"))
        expected_figures = sorted(int(_as_int_or_none(v) or 0)
                                  for v in figure_mapping.values())
        figure_count = len(state.get("figures") or [])
        checks.append(Check(
            name="figure_numbering_contiguous",
            passed=(bool(figure_mapping)
                    and dense_numbers(expected_figures)
                    and figure_labels == expected_figures
                    and not (figure_state.get("gaps") or [])
                    and not (figure_state.get("duplicates") or [])
                    and not (figure_state.get("unresolved") or [])
                    and len(expected_figures) == figure_count),
            detail=(f"统一标签 {figure_labels}，映射值 {expected_figures}，"
                    f"声明 {figure_count} 个，缺号 "
                    f"{figure_state.get('gaps') or '无'}，悬空引用 "
                    f"{figure_state.get('unresolved') or '无'}"),
            evidence=ARTIFACT_NUMBERING))

        # 6. 表编号：同上，独立前缀与独立计数
        table_labels = sorted({int(match.group(1)) for match in
                               re.finditer(r"Table\s+0*(\d{1,3})", body_join)})
        table_state = _as_mapping(state.get("table_numbering"))
        table_mapping = _as_mapping(table_state.get("mapping"))
        expected_tables = sorted(int(_as_int_or_none(v) or 0)
                                 for v in table_mapping.values())
        table_count = len(state.get("tables") or [])
        checks.append(Check(
            name="table_numbering_contiguous",
            passed=(bool(table_mapping)
                    and dense_numbers(expected_tables)
                    and table_labels == expected_tables
                    and not (table_state.get("gaps") or [])
                    and not (table_state.get("duplicates") or [])
                    and not (table_state.get("unresolved") or [])
                    and len(expected_tables) == table_count),
            detail=(f"统一标签 {table_labels}，映射值 {expected_tables}，"
                    f"声明 {table_count} 个，缺号 "
                    f"{table_state.get('gaps') or '无'}，悬空引用 "
                    f"{table_state.get('unresolved') or '无'}"),
            evidence=ARTIFACT_NUMBERING))

        # 7. 引用键全部解析：数值引用可解析、参考文献编号连续
        citation_state = _as_mapping(state.get("citations"))
        numbers = _as_mapping(citation_state.get("numbers"))
        unresolved = _as_str_list(citation_state.get("unresolved"))
        reference_order = _as_str_list(citation_state.get("reference_order"))
        numbered = sorted(int(_as_int_or_none(value) or 0)
                          for value in numbers.values())
        labels_ok = all(
            (f"[{int(_as_int_or_none(value) or 0)}]" in body_join)
            or (f"[{int(_as_int_or_none(value) or 0)}," in body_join)
            for value in numbers.values())
        checks.append(Check(
            name="citation_keys_all_resolved",
            passed=(not unresolved and not _as_str_list(
                citation_state.get("declared_unresolved"))
                and dense_numbers(numbered)
                and len(numbers) == len(numbered)
                and len(reference_order) >= len(numbers)
                and labels_ok),
            detail=(f"引用键 {len(numbers)} 个，编号 {numbered}，未解析 "
                    f"{unresolved or '无'}，参考文献 {len(reference_order)} 条，"
                    f"正文数值标签齐备={labels_ok}"),
            evidence=ARTIFACT_REFS))

        # 8. PDF 字节结构合法（重读盘上产物，重新解析 xref）
        try:
            pdf_bytes = self.store.resolve(ARTIFACT_PDF).read_bytes()
        except (FileNotFoundError, OSError):
            pdf_bytes = b""
        pdf_check = validate_pdf_bytes(pdf_bytes) if pdf_bytes else {}
        checks.append(Check(
            name="pdf_is_structurally_valid",
            passed=bool(pdf_check.get("all_ok")),
            detail=(f"头={pdf_check.get('header_ok')} xref偏移="
                    f"{pdf_check.get('xref_offset_matches')} 逐对象偏移="
                    f"{pdf_check.get('all_offsets_match')} /Size="
                    f"{pdf_check.get('size_matches')} 页数="
                    f"{pdf_check.get('page_count_matches')} "
                    f"EOF={pdf_check.get('eof_ok')}"),
            evidence=ARTIFACT_PDF))

        # 9. PDF 布局记录与字节解析一致（页数/对象数/xref 偏移）
        layout = {}
        try:
            layout = io.read_json(self.store.resolve(ARTIFACT_LAYOUT))
        except (FileNotFoundError, OSError, ValueError):
            layout = {}
        layout_offsets = _as_mapping(layout.get("object_offsets")) \
            if isinstance(layout, dict) else {}
        parsed_offsets = pdf_check.get("object_offsets") or {}
        checks.append(Check(
            name="pdf_layout_matches_bytes",
            passed=(bool(layout)
                    and int(layout.get("page_count") or -1)
                    == int(pdf_check.get("page_objects") or -2)
                    and {str(k): int(v) for k, v in layout_offsets.items()}
                    == {str(k): int(v) for k, v in parsed_offsets.items()}
                    and int(layout.get("xref_offset") or -1)
                    == int(pdf_check.get("startxref_value") or -2)),
            detail=(f"布局页数 {layout.get('page_count')} vs 字节页对象 "
                    f"{pdf_check.get('page_objects')}；xref 偏移 "
                    f"{layout.get('xref_offset')} vs "
                    f"{pdf_check.get('startxref_value')}"),
            evidence=ARTIFACT_LAYOUT))

        # 10. PDF 内容确实承载统一后的图表标签（从内容流取回文本）
        pdf_text = "\n".join(extract_pdf_text(pdf_bytes)) if pdf_bytes else ""
        figure_labels_in_pdf = all(
            f"Figure {number}" in pdf_text for number in expected_figures) \
            if expected_figures else False
        table_labels_in_pdf = all(
            f"Table {number}" in pdf_text for number in expected_tables) \
            if expected_tables else False
        checks.append(Check(
            name="pdf_contains_unified_labels",
            passed=(figure_labels_in_pdf and table_labels_in_pdf
                    and all(_as_str(item.get("id")) in pdf_text
                            for item in (state.get("figures") or []))),
            detail=(f"PDF 文本行 {len(pdf_text.splitlines())} 行；图标签齐备="
                    f"{figure_labels_in_pdf}；表标签齐备={table_labels_in_pdf}"),
            evidence=ARTIFACT_PDF))

        # 11. 问题清单 CSV 与结构化结果逐条一致
        try:
            issue_csv = io.read_csv(self.store.resolve(ARTIFACT_ISSUES))
        except (FileNotFoundError, OSError, ValueError):
            issue_csv = []
        state_issues = state.get("issues") or []
        severity_pairs = sorted(
            (str(row.get("severity")), str(row.get("code")))
            for row in issue_csv)
        bundle_pairs = sorted((issue.severity, issue.code)
                              for issue in bundle.issues)
        checks.append(Check(
            name="issues_csv_matches_state",
            passed=(len(issue_csv) == len(state_issues) == len(bundle.issues)
                    and severity_pairs == bundle_pairs),
            detail=(f"CSV {len(issue_csv)} 行 / JSON {len(state_issues)} 条 / "
                    f"内存 {len(bundle.issues)} 条，严重度-代码完全一致="
                    f"{severity_pairs == bundle_pairs}"),
            evidence=ARTIFACT_ISSUES))

        # 12. 整合指纹可由产物载荷重算
        stored_payload = state.get("fingerprint_payload") or {}
        recomputed = sha256_obj(stored_payload) if stored_payload else ""
        section_hashes_ok = bool(stored_payload) and all(
            entry.get("body_sha256") == sha256_text(_as_str(item.get("body")))
            for entry, item in zip(stored_payload.get("sections") or [],
                                   sections))
        checks.append(Check(
            name="fingerprint_recomputable",
            passed=(bool(recomputed)
                    and recomputed == _as_str(state.get("fingerprint"))
                    and section_hashes_ok),
            detail=(f"重算指纹 {recomputed[:16]}… vs 记录 "
                    f"{_as_str(state.get('fingerprint'))[:16]}…；"
                    f"章节正文哈希一致={section_hashes_ok}"),
            evidence=ARTIFACT_STATE))

        # 13. 内嵌自测规模与结果
        self_passed = sum(1 for case in self.selftest_results
                          if case.get("passed"))
        checks.append(Check(
            name="module_self_test_sufficient",
            passed=(len(self.selftest_results) >= 40
                    and self_passed == len(self.selftest_results)
                    and self.store.exists(ARTIFACT_SELFTEST)),
            detail=(f"内嵌自测 {self_passed}/{len(self.selftest_results)} 通过，"
                    "要求 >= 40 且全过"),
            evidence=ARTIFACT_SELFTEST))

        return checks


STEP_CLASS = Step082


# ---------------------------------------------------------------------------
# 15. 命令行入口
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 082 full_draft_v1：整合章节并产出合法 PDF 全文初稿")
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
