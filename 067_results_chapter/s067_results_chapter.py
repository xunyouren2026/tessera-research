# -*- coding: utf-8 -*-
"""步骤 067/100 · results_chapter（结果章节）。

规格（来自项目根 steps_data.py，本模块不复制一份看起来一样的假规格）：
    职责  : 写结果章节：只陈述数字与事实
    输入  : 057-066（本步以 067_input.json 汇总登记结果章节稿、结果文件、
            阴性结果清单、假设编号与术语规范）
    输出  : 结果章节稿
    产物  : outputs/067_results_chapter.md
    验收  : 结果与讨论分离；每个数字可回溯到具体文件；阴性结果同样呈现

本模块做的是一件真实、有限、可验证的软件工作：把「结果章节稿 + 结果文件
登记（含可复算数值）+ 阴性结果清单 + 假设编号 + 术语规范」变成带结构校验、
数字溯源复算、集合比对、版本指纹与多格式渲染的结构化记录。具体做：

    1. 章节结构校验：把每个小节按 kind 分为结果段与讨论段；用可覆盖的
       讨论/推测性表述词表程序化扫描结果段，命中即判不合格并列出位置
       （小节编号、段落序号、命中词、上下文）。
    2. 数字溯源：正则抽取正文全部带来源引用键的数值陈述
       （形如 ``0.720 [@RF1:baseline_acc]``）；每个键必须解析到输入登记的
       结果文件与指标；数值须能从登记的公式真实复算或按 literal 逐字匹配；
       悬空键、数值不符、裸数字（无键数值）逐条留痕判不合格。
    3. 阴性结果覆盖：把登记的阴性/未达标结果集合与正文中 [NEG:编号] 标记
       集合做程序化比对，遗漏即判不合格并列出遗漏项；禁止只报阳性。
    4. 表格数字与正文数字一致性、结果与假设编号对应、章节编号连续性、
       术语一致性、版本指纹、Markdown 主产物 + JSON/CSV 数字溯源表 +
       阴性清单 + 扫描报告等多格式渲染。

它明确不做、也绝不伪装做的事：
    * 不代替研究者撰写结果结论，不生成看起来合理的推测文字；章节正文、
      数字、阴性条目、假设编号、术语表全部来自 067_input.json，缺输入即阻塞。
    * 不把讨论性推测混入结果段；扫描命中即如实列出，不静默删改正文。
    * 不隐藏阴性结果；登记清单与正文标记集合做双向集合比对并留痕。
    * 不把「引用键格式合法」谎称为「数值已核实」；数值必须经公式复算或
      逐字匹配才记为 matched，报告显式写出复算口径与容差。
    * 不把自检合成数据冒充真实材料：selftest 模式产物携带
      SYNTHETIC_SELFTEST 数据血缘标记与规定 notice。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包；
所有文本规范化、正则解析、数值复算、正态分布近似、分位数、编辑距离、
集合比对、渲染与自测均在本文件内真实实现，可直接单跑：

    python 067_results_chapter/s067_results_chapter.py --self-test
    python 067_results_chapter/s067_results_chapter.py --selftest
    python -m research_agent run 067 --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（067_results_chapter/），不是 Python 包。
# 加入项目根，使 `python 067_results_chapter/s067_results_chapter.py --self-test`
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
# 0. 常量、默认方法学参数与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 67
SLUG = "results_chapter"

ARTIFACT_MD = "067_results_chapter.md"
ARTIFACT_CHAPTER_JSON = "067_chapter.json"
ARTIFACT_PROVENANCE_JSON = "067_number_provenance.json"
ARTIFACT_PROVENANCE_CSV = "067_number_provenance.csv"
ARTIFACT_NEGATIVE_JSON = "067_negative_findings.json"
ARTIFACT_SCAN_REPORT = "067_scan_report.json"
ARTIFACT_FINGERPRINT = "067_version_fingerprint.json"
ARTIFACT_SELFTEST = "067_self_test.json"
ARTIFACT_VERIFICATION = "067_verification.json"

INPUT_NAME = "067_input"
UPSTREAM_PROBE_NUM = 58

DEFAULT_ABS_TOL = 1e-6
DEFAULT_CITE_GAP_CHARS = 24
MAX_CITE_GAP_CHARS = 64
MIN_RESULT_SECTIONS = 1
MIN_DISCUSSION_SECTIONS = 1

# 结果段禁止出现的讨论类 / 推测性表述（默认集合；可由配置或输入扩展覆盖）。
# 这些词只表示语气与推断方式，不包含任何科研结论或方向名。
DEFAULT_DISCUSSION_MARKERS: tuple[str, ...] = (
    "可能", "或许", "似乎", "推测", "推断", "暗示", "提示", "意味着",
    "归因于", "有待", "尚需", "大概是", "可以解释为", "我们认为",
    "我们推测", "有望", "倾向于", "不排除", "疑似", "presumably",
    "suggest", "suggests", "indicate", "indicates", "imply", "implies",
    "likely", "unlikely", "may", "might", "could", "appears",
    "speculate", "hypothesize", "we believe", "we interpret",
    "it seems", "potential explanation",
)

SECTION_KINDS = frozenset({"results", "discussion"})
NEGATIVE_KINDS = frozenset({
    "no_significant_difference", "below_threshold", "null_effect",
    "no_improvement", "non_significant", "failed_to_reach",
})
FORMULA_OPS = frozenset({
    "literal", "ratio", "percent", "diff", "sum", "mean", "count", "product",
})

PROVENANCE_FIELDS: tuple[str, ...] = (
    "section_number", "para_index", "raw_number", "cited_value",
    "file_ref", "metric_key", "source_path", "registered_value",
    "recomputed_value", "verdict", "note",
)
NEGATIVE_FIELDS: tuple[str, ...] = (
    "finding_id", "hypothesis_id", "kind", "statement", "source_file",
    "marker", "appears_in_text", "occurrences",
)
SCAN_DIMENSIONS: tuple[str, ...] = (
    "results_discussion_separation", "number_source_keys", "number_recompute",
    "negative_coverage", "table_narrative_consistency", "hypothesis_mapping",
    "section_numbering", "terminology_consistency",
)

# 独立数值 token：负向后视排除嵌在标识符（RF1 / H2 / N1 / h2_pvalue）里的数字。
TOKEN_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_@:])-?\d+(?:\.\d+)?(?![\d.])"
)
NEG_TAG_RE = re.compile(r"\[NEG:([A-Za-z0-9_]+)\]")
HYP_TAG_RE = re.compile(r"@(H\d+)\b")
FILE_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")
METRIC_KEY_RE = re.compile(r"^[A-Za-z0-9_]+$")
SECTION_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)*$")
TERM_RE = re.compile(r"[^\W_]+", re.UNICODE)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def build_cite_re(gap_chars: int) -> re.Pattern[str]:
    """构造「数值 + 可选单位文字 + [@文件:指标]」来源引用键正则。

    gap_chars 限制数值与引用键之间允许的非数字字符数，避免跨过另一个数值
    或跨过已有引用键造成误配；该参数可由方法学配置覆盖。
    """
    limit = max(0, min(int(gap_chars), MAX_CITE_GAP_CHARS))
    pattern = (
        r"(?<![A-Za-z0-9_@:])"
        r"(?P<num>-?\d+(?:\.\d+)?)"
        r"(?P<gap>[^0-9@\[\]]{0," + str(limit) + r"}?)"
        r"\[@(?P<file>[A-Za-z0-9_]+):(?P<key>[A-Za-z0-9_]+)\]"
    )
    return re.compile(pattern)


CITE_RE = build_cite_re(DEFAULT_CITE_GAP_CHARS)

# ---------------------------------------------------------------------------
# 1. 领域异常类（区分输入不合规与程序内部错误）
# ---------------------------------------------------------------------------


class ChapterSchemaError(ValueError):
    """输入章节材料结构不合规（缺字段、kind 非法、编号格式错误等）。"""


class CitationError(ValueError):
    """来源引用键无法解析或指向未登记的键。"""


class ProvenanceError(ValueError):
    """数值溯源复算过程中出现不可恢复的不一致。"""


class NumberingError(ValueError):
    """章节编号非法或无法解析为多级序号。"""


class FormulaError(ValueError):
    """结果文件登记的复算公式非法（缺操作数、除零、未知算子）。"""


class AnalysisInvariantError(RuntimeError):
    """程序内部聚合不变量被破坏，属于实现错误而非输入问题。"""


class SelfTestFailure(AssertionError):
    """自测参考值断言未通过（仅由 self_test 辅助逻辑使用）。"""


# ---------------------------------------------------------------------------
# 2. 数据模型（每个都有 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class MetricRecord:
    """结果文件登记里的一条指标：登记值 + 可真实复算的公式。"""

    key: str
    value: float
    formula: dict[str, Any]
    unit: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "value": self.value,
            "formula": dict(self.formula), "unit": self.unit, "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "MetricRecord":
        return cls(
            key=str(raw["key"]),
            value=float(raw["value"]),
            formula=dict(raw.get("formula") or {}),
            unit=str(raw.get("unit", "")),
            note=str(raw.get("note", "")),
        )


@dataclass
class ResultFile:
    """一个被登记的结果文件：键必须解析到这里，数值才能回溯到具体文件。"""

    file_id: str
    path: str
    sha256: str = ""
    note: str = ""
    metrics: list[MetricRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_id": self.file_id, "path": self.path,
            "sha256": self.sha256, "note": self.note,
            "metrics": [m.to_dict() for m in self.metrics],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ResultFile":
        return cls(
            file_id=str(raw["file_id"]),
            path=str(raw["path"]),
            sha256=str(raw.get("sha256", "")),
            note=str(raw.get("note", "")),
            metrics=[MetricRecord.from_dict(m)
                     for m in raw.get("metrics", [])],
        )


@dataclass
class Section:
    """结果章节的一个小节：编号、标题、段类型、假设归属、段落与表格。"""

    number: str
    heading: str
    kind: str
    hypothesis_ids: list[str] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number, "heading": self.heading, "kind": self.kind,
            "hypothesis_ids": list(self.hypothesis_ids),
            "paragraphs": list(self.paragraphs), "tables": list(self.tables),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Section":
        return cls(
            number=str(raw["number"]),
            heading=str(raw["heading"]),
            kind=str(raw["kind"]),
            hypothesis_ids=[str(x) for x in raw.get("hypothesis_ids", [])],
            paragraphs=[str(x) for x in raw.get("paragraphs", [])],
            tables=[str(x) for x in raw.get("tables", [])],
        )


@dataclass
class Term:
    """术语规范：规范用词 + 禁止出现的别名。"""

    canonical: str
    forbidden_aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"canonical": self.canonical,
                "forbidden_aliases": list(self.forbidden_aliases)}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Term":
        return cls(canonical=str(raw["canonical"]),
                   forbidden_aliases=[str(x) for x in
                                     raw.get("forbidden_aliases", [])])


@dataclass
class Hypothesis:
    """登记的假设编号与陈述。"""

    hypothesis_id: str
    statement: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"hypothesis_id": self.hypothesis_id,
                "statement": self.statement}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Hypothesis":
        return cls(hypothesis_id=str(raw["hypothesis_id"]),
                   statement=str(raw.get("statement", "")))


@dataclass
class NegativeFinding:
    """登记的阴性 / 未达标结果，必须在正文中完整呈现。"""

    finding_id: str
    hypothesis_id: str
    kind: str
    statement: str
    source_file: str = ""
    marker: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "hypothesis_id": self.hypothesis_id, "kind": self.kind,
            "statement": self.statement, "source_file": self.source_file,
            "marker": self.marker,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "NegativeFinding":
        return cls(
            finding_id=str(raw["finding_id"]),
            hypothesis_id=str(raw["hypothesis_id"]),
            kind=str(raw["kind"]),
            statement=str(raw["statement"]),
            source_file=str(raw.get("source_file", "")),
            marker=str(raw.get("marker", "")),
        )


@dataclass
class NumberStatement:
    """正文中一处带来源引用键的数值陈述。"""

    section_number: str
    para_index: int
    raw_number: str
    value: float
    file_ref: str
    metric_key: str
    char_pos: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_number": self.section_number,
            "para_index": self.para_index, "raw_number": self.raw_number,
            "value": self.value, "file_ref": self.file_ref,
            "metric_key": self.metric_key, "char_pos": self.char_pos,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "NumberStatement":
        return cls(
            section_number=str(raw["section_number"]),
            para_index=int(raw["para_index"]),
            raw_number=str(raw["raw_number"]),
            value=float(raw["value"]),
            file_ref=str(raw["file_ref"]),
            metric_key=str(raw["metric_key"]),
            char_pos=int(raw["char_pos"]),
        )


@dataclass
class ScanIssue:
    """一处扫描命中 / 违规，带维度、位置、命中标记与上下文。"""

    dimension: str
    severity: str
    location: str
    marker: str
    context: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension, "severity": self.severity,
            "location": self.location, "marker": self.marker,
            "context": self.context, "message": self.message,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ScanIssue":
        return cls(
            dimension=str(raw["dimension"]),
            severity=str(raw["severity"]),
            location=str(raw["location"]),
            marker=str(raw["marker"]),
            context=str(raw["context"]),
            message=str(raw["message"]),
        )


@dataclass
class ProvenanceRow:
    """数字溯源表一行：逐条留痕「正文数值 -> 登记文件 -> 复算结果」。"""

    section_number: str
    para_index: int
    raw_number: str
    cited_value: float
    file_ref: str
    metric_key: str
    source_path: str
    registered_value: float | None
    recomputed_value: float | None
    verdict: str
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_number": self.section_number,
            "para_index": self.para_index, "raw_number": self.raw_number,
            "cited_value": self.cited_value, "file_ref": self.file_ref,
            "metric_key": self.metric_key, "source_path": self.source_path,
            "registered_value": self.registered_value,
            "recomputed_value": self.recomputed_value,
            "verdict": self.verdict, "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ProvenanceRow":
        reg = raw.get("registered_value")
        rec = raw.get("recomputed_value")
        return cls(
            section_number=str(raw["section_number"]),
            para_index=int(raw["para_index"]),
            raw_number=str(raw["raw_number"]),
            cited_value=float(raw["cited_value"]),
            file_ref=str(raw["file_ref"]),
            metric_key=str(raw["metric_key"]),
            source_path=str(raw["source_path"]),
            registered_value=None if reg is None else float(reg),
            recomputed_value=None if rec is None else float(rec),
            verdict=str(raw["verdict"]),
            note=str(raw.get("note", "")),
        )


@dataclass
class Chapter:
    """结果章节稿：标题、版本标签、小节序列与数据来源声明。"""

    title: str
    version_tag: str
    sections: list[Section] = field(default_factory=list)
    data_origin: str = ""
    notice: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title, "version_tag": self.version_tag,
            "sections": [s.to_dict() for s in self.sections],
            "data_origin": self.data_origin, "notice": self.notice,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Chapter":
        return cls(
            title=str(raw["title"]),
            version_tag=str(raw["version_tag"]),
            sections=[Section.from_dict(s) for s in raw.get("sections", [])],
            data_origin=str(raw.get("data_origin", "")),
            notice=str(raw.get("notice", "")),
        )


@dataclass
class ChapterInput:
    """067_input.json 的完整结构化装载结果。"""

    chapter: Chapter
    result_files: list[ResultFile] = field(default_factory=list)
    negative_results: list[NegativeFinding] = field(default_factory=list)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    terminology: list[Term] = field(default_factory=list)
    scan_settings: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    version_tag: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter": self.chapter.to_dict(),
            "result_files": [f.to_dict() for f in self.result_files],
            "negative_results": [n.to_dict() for n in self.negative_results],
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "terminology": [t.to_dict() for t in self.terminology],
            "scan_settings": dict(self.scan_settings),
            "description": self.description,
            "version_tag": self.version_tag,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ChapterInput":
        return cls(
            chapter=Chapter.from_dict(raw["chapter"]),
            result_files=[ResultFile.from_dict(f)
                          for f in raw.get("result_files", [])],
            negative_results=[NegativeFinding.from_dict(n)
                              for n in raw.get("negative_results", [])],
            hypotheses=[Hypothesis.from_dict(h)
                        for h in raw.get("hypotheses", [])],
            terminology=[Term.from_dict(t)
                         for t in raw.get("terminology", [])],
            scan_settings=dict(raw.get("scan_settings") or {}),
            description=str(raw.get("description", "")),
            version_tag=str(raw.get("version_tag", "")),
        )


# ---------------------------------------------------------------------------
# 3. 内联真实算法函数：文本规范化、数值解析、数值内核、集合比对
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意空白折叠为单空格并去首尾空白，不改变字符大小写。"""
    return re.sub(r"\s+", " ", str(text)).strip()


def fold_unicode(text: str) -> str:
    """NFKD 折叠 + 小写化，用于英文标记词的稳健匹配。"""
    return unicodedata.normalize("NFKD", str(text)).casefold()


def normalize_term(text: str) -> str:
    """术语/标记词规范化：折叠空白与 Unicode，保留中文原样。"""
    return normalize_whitespace(unicodedata.normalize("NFKC", str(text)))


def parse_number(raw: Any) -> float:
    """把数值 token 解析为 float；支持千分位逗号、百分号与 Unicode 负号。"""
    text = str(raw).strip().replace("\u2212", "-").replace(",", "")
    text = text.replace("%", "").replace("\uff05", "")
    if not text:
        raise ProvenanceError("空字符串不能解析为数值")
    try:
        return float(text)
    except ValueError as exc:
        raise ProvenanceError(f"无法解析数值 {raw!r}") from exc


def approx_equal(left: Any, right: Any, tol: float = DEFAULT_ABS_TOL) -> bool:
    """绝对容差比较；两侧须为有限数值，非数值一律判不等。"""
    try:
        a = float(left)
        b = float(right)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(a) and math.isfinite(b)):
        return False
    return abs(a - b) <= float(tol)


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离，用于术语近似诊断。"""
    a, b = str(left), str(right)
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _erf_approx(x: float) -> float:
    """Abramowitz-Stegun 7.1.26 误差函数近似（纯标准库数值内核）。"""
    sign = 1.0 if x >= 0 else -1.0
    ax = abs(float(x))
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
             - 0.284496736) * t + 0.254829592) * t
    y = 1.0 - poly * math.exp(-ax * ax)
    return sign * y


def normal_cdf(x: float) -> float:
    """标准正态分布 CDF，用 erf 近似；供自测已知参考值校验。"""
    return 0.5 * (1.0 + _erf_approx(float(x) / math.sqrt(2.0)))


def percentile(values: Sequence[float], p: float) -> float:
    """线性插值分位数（p 取 0..1），用于扫描报告里的数值分布摘要。"""
    if not values:
        raise FormulaError("分位数计算需要非空数值序列")
    ordered = sorted(float(v) for v in values)
    q = float(p)
    if q <= 0.0:
        return ordered[0]
    if q >= 1.0:
        return ordered[-1]
    idx = q * (len(ordered) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def summarize_values(values: Sequence[float]) -> dict[str, Any]:
    """对一组数值给出 min/q1/median/q3/max/mean 的真实分布摘要。"""
    if not values:
        return {"count": 0, "min": None, "q1": None, "median": None,
                "q3": None, "max": None, "mean": None}
    nums = [float(v) for v in values]
    return {
        "count": len(nums),
        "min": min(nums),
        "q1": percentile(nums, 0.25),
        "median": percentile(nums, 0.5),
        "q3": percentile(nums, 0.75),
        "max": max(nums),
        "mean": sum(nums) / len(nums),
    }


def _need_number(formula: Mapping[str, Any], key: str) -> float:
    """从公式登记里取一个必需数值操作数，缺键或非数值即抛 FormulaError。"""
    if key not in formula:
        raise FormulaError(f"公式缺操作数 {key!r}")
    try:
        value = float(formula[key])
    except (TypeError, ValueError) as exc:
        raise FormulaError(f"公式操作数 {key!r} 非数值") from exc
    if not math.isfinite(value):
        raise FormulaError(f"公式操作数 {key!r} 非有限数值")
    return value


def _need_items(formula: Mapping[str, Any]) -> list[float]:
    """从公式登记里取 items 数列并逐项校验为有限数值。"""
    raw = formula.get("items")
    if not isinstance(raw, (list, tuple)):
        raise FormulaError("公式缺 items 数列")
    out: list[float] = []
    for item in raw:
        try:
            value = float(item)
        except (TypeError, ValueError) as exc:
            raise FormulaError("items 含非数值元素") from exc
        if not math.isfinite(value):
            raise FormulaError("items 含非有限数值")
        out.append(value)
    return out


def compute_formula(formula: Mapping[str, Any]) -> float:
    """真实复算结果文件登记的公式，返回可 machine-check 的数值。

    支持的算子：literal（逐字匹配登记值）、ratio（分子/分母）、
    percent（分子/分母*100）、diff（left-right）、sum、mean、count、
    product。除零、空均值、未知算子一律抛 FormulaError，绝不静默兜底。
    """
    if not isinstance(formula, Mapping):
        raise FormulaError("公式登记必须是对象")
    op = str(formula.get("op", "")).strip()
    if op not in FORMULA_OPS:
        raise FormulaError(f"未知复算算子 {op!r}")
    if op == "literal":
        return _need_number(formula, "value")
    if op in ("ratio", "percent"):
        num = _need_number(formula, "numerator")
        den = _need_number(formula, "denominator")
        if den == 0:
            raise FormulaError("ratio/percent 公式分母为零")
        return num / den if op == "ratio" else num / den * 100.0
    if op == "diff":
        return _need_number(formula, "left") - _need_number(formula, "right")
    if op == "sum":
        return float(sum(_need_items(formula)))
    if op == "mean":
        items = _need_items(formula)
        if not items:
            raise FormulaError("mean 公式的 items 为空")
        return float(sum(items) / len(items))
    if op == "count":
        return float(len(_need_items(formula)))
    items = _need_items(formula)
    if not items:
        raise FormulaError("product 公式的 items 为空")
    product = 1.0
    for value in items:
        product *= value
    return product


def format_number(value: float) -> str:
    """把数值格式化为紧凑字符串（与 io._md_cell 口径一致）。"""
    return f"{float(value):.6g}"


def sha256_text(text: str) -> str:
    """对 UTF-8 文本计算 SHA-256 十六进制摘要。"""
    return io.sha256_bytes(str(text).encode(io.ENCODING))


def sha256_canonical(obj: Any) -> str:
    """对任意 JSON 可序列化对象计算稳定摘要（框架用排序键，顺序无关）。"""
    return io.sha256_obj(obj)


def parse_cite_key(raw: str) -> tuple[str, str]:
    """解析 ``FILE:KEY`` 形式的来源引用键，非法格式抛 CitationError。"""
    text = str(raw).strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise CitationError(f"来源引用键格式非法：{text!r}")
    file_ref, metric_key = parts[0].strip(), parts[1].strip()
    if not FILE_ID_RE.match(file_ref) or not METRIC_KEY_RE.match(metric_key):
        raise CitationError(f"来源引用键含非法字符：{text!r}")
    return file_ref, metric_key


def extract_number_statements(section_number: str, para_index: int,
                             text: str,
                             cite_re: re.Pattern[str]) -> list[NumberStatement]:
    """抽取一段正文里全部带来源引用键的数值陈述。"""
    out: list[NumberStatement] = []
    for match in cite_re.finditer(str(text)):
        out.append(NumberStatement(
            section_number=section_number,
            para_index=para_index,
            raw_number=match.group("num"),
            value=parse_number(match.group("num")),
            file_ref=match.group("file"),
            metric_key=match.group("key"),
            char_pos=match.start("num"),
        ))
    return out


def find_bare_numbers(text: str,
                      cited_start_positions: Iterable[int]) -> list[dict[str, Any]]:
    """找出正文中未带来源引用键的裸数字，逐条给出位置与上下文。"""
    cited = set(int(p) for p in cited_start_positions)
    bare: list[dict[str, Any]] = []
    for match in TOKEN_NUM_RE.finditer(str(text)):
        if match.start() in cited:
            continue
        bare.append({
            "position": match.start(),
            "raw": match.group(0),
            "context": str(text)[max(0, match.start() - 14):match.end() + 14],
        })
    return bare


def detect_discussion_markers(text: str,
                              markers: Sequence[str]) -> list[dict[str, Any]]:
    """扫描一段文字里的讨论类 / 推测性表述，返回命中词、位置与上下文。

    中文标记按字面匹配，英文标记按词边界匹配，避免把普通单词子串误命中。
    """
    hits: list[dict[str, Any]] = []
    body = str(text)
    folded = fold_unicode(body)
    for marker in markers:
        term = str(marker).strip()
        if not term:
            continue
        if CJK_RE.search(term):
            pattern = re.compile(re.escape(term))
            for match in pattern.finditer(body):
                hits.append({
                    "marker": term, "position": match.start(),
                    "context": body[max(0, match.start() - 14):
                                    match.end() + 14],
                })
        else:
            pattern = re.compile(r"\b" + re.escape(fold_unicode(term)) + r"\b")
            for match in pattern.finditer(folded):
                hits.append({
                    "marker": term, "position": match.start(),
                    "context": body[max(0, match.start() - 14):
                                    match.end() + 14],
                })
    hits.sort(key=lambda h: (h["position"], h["marker"]))
    return hits


def parse_section_number(raw: str) -> tuple[int, ...]:
    """把章节编号解析为多级整数元组，如 ``3.2`` -> ``(3, 2)``。"""
    text = str(raw).strip()
    if not SECTION_NUMBER_RE.match(text):
        raise NumberingError(f"非法章节编号 {text!r}")
    parts = tuple(int(p) for p in text.split("."))
    if any(p <= 0 for p in parts):
        raise NumberingError(f"章节编号含非正级数 {text!r}")
    return parts


def check_numbering_continuity(raw_numbers: Sequence[str]) -> list[dict[str, Any]]:
    """检查章节编号序列的连续性与唯一性，返回断点明细。

    规则：同一章（相同首级）内的子编号必须从 1 起严格 +1 递增；
    升章（如 3.3 -> 4）要求首级 +1；细分（如 3 -> 3.1）要求子级从 1 起。
    重复编号、回退、跳号均列为断点。
    """
    issues: list[dict[str, Any]] = []
    parsed: list[tuple[str, tuple[int, ...]]] = []
    for raw in raw_numbers:
        try:
            parsed.append((str(raw), parse_section_number(raw)))
        except NumberingError as exc:
            issues.append({"kind": "invalid", "number": str(raw),
                           "message": str(exc)})
    seen: dict[tuple[int, ...], str] = {}
    for raw, value in parsed:
        if value in seen:
            issues.append({"kind": "duplicate", "number": raw,
                           "message": f"编号 {raw} 与 {seen[value]} 重复"})
        else:
            seen[value] = raw
    prev: tuple[int, ...] | None = None
    prev_raw = ""
    for raw, value in parsed:
        if prev is not None:
            gap = _numbering_gap(prev, value)
            if gap:
                issues.append({"kind": "gap", "number": raw,
                               "message": f"{prev_raw} -> {raw}：{gap}"})
        prev = value
        prev_raw = raw
    return issues


def _numbering_gap(prev: tuple[int, ...], curr: tuple[int, ...]) -> str:
    """判定相邻两个编号之间是否连续，返回断点说明（连续返回空串）。"""
    if len(prev) == 2 and len(curr) == 2 and prev[0] == curr[0]:
        if curr[1] != prev[1] + 1:
            return f"同级子编号应为 {prev[1] + 1}，实际 {curr[1]}"
        return ""
    if len(prev) == 1 and len(curr) == 1:
        if curr[0] != prev[0] + 1:
            return f"章号应为 {prev[0] + 1}，实际 {curr[0]}"
        return ""
    if len(prev) == 2 and len(curr) == 1:
        if curr[0] != prev[0] + 1:
            return f"升章应为 {prev[0] + 1}，实际 {curr[0]}"
        return ""
    if len(prev) == 1 and len(curr) == 2:
        if curr[0] != prev[0] or curr[1] != 1:
            return f"细分应为 {prev[0]}.1，实际 {curr[0]}.{curr[1]}"
        return ""
    if curr <= prev:
        return "编号未递增"
    return ""


def scan_terminology(sections: Sequence[Section],
                     terms: Sequence[Term]) -> list[ScanIssue]:
    """扫描正文中术语禁用别名，命中即列出位置、别名与规范用词建议。"""
    issues: list[ScanIssue] = []
    for section in sections:
        for para_index, para in enumerate(section.paragraphs, 1):
            for term in terms:
                for alias in term.forbidden_aliases:
                    for match in re.finditer(re.escape(alias), str(para)):
                        issues.append(ScanIssue(
                            dimension="terminology_consistency",
                            severity="error",
                            location=f"{section.number}/p{para_index}",
                            marker=alias,
                            context=str(para)[max(0, match.start() - 12):
                                              match.end() + 12],
                            message=(f"术语应使用 {term.canonical!r}，"
                                     f"禁用别名 {alias!r}；最接近规范词 "
                                     f"{nearest_canonical(alias, terms)!r}"),
                        ))
    return issues


def nearest_canonical(alias: str, terms: Sequence[Term]) -> str:
    """用编辑距离给不规范别名找最接近的规范用词（术语诊断用）。"""
    if not terms:
        return ""
    scored = [(levenshtein(str(alias), t.canonical), t.canonical)
              for t in terms]
    scored.sort(key=lambda pair: (pair[0], pair[1]))
    return scored[0][1]


def extract_table_numbers(table_text: str) -> list[float]:
    """抽取 Markdown 表格里的数值单元格（跳过表头文字与对齐行）。"""
    values: list[float] = []
    for line in str(table_text).splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if re.fullmatch(r"[|\-:\s]+", stripped):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        for cell in cells:
            token = TOKEN_NUM_RE.search(cell)
            if token and token.group(0) == cell.strip():
                values.append(parse_number(cell.strip()))
    return values


def multiset_difference(left: Counter, right: Counter) -> dict[float, int]:
    """多重集差：left 中超出 right 的部分，只保留正差，供一致性比对。"""
    out: dict[float, int] = {}
    for value, count in left.items():
        extra = int(count) - int(right.get(value, 0))
        if extra > 0:
            out[float(value)] = extra
    return out


def compare_id_sets(registered: Iterable[str],
                    referenced: Iterable[str]) -> dict[str, Any]:
    """双向集合比对：登记未引用（遗漏）与引用未登记（悬空）。"""
    reg = set(str(x) for x in registered)
    ref = set(str(x) for x in referenced)
    return {
        "registered": sorted(reg), "referenced": sorted(ref),
        "missing": sorted(reg - ref), "dangling": sorted(ref - reg),
    }


def extract_neg_tags(text: str) -> list[str]:
    """抽取正文里全部 [NEG:编号] 标记（按出现顺序，可重复）。"""
    return [m.group(1) for m in NEG_TAG_RE.finditer(str(text))]


def extract_hyp_tags(text: str) -> list[str]:
    """抽取正文里全部 @H编号 假设标记（按出现顺序，可重复）。"""
    return [m.group(1) for m in HYP_TAG_RE.finditer(str(text))]


def chapter_paragraph_text(sections: Sequence[Section]) -> str:
    """把全部小节段落拼成单一文本，供标记集合抽取。"""
    return "\n".join(p for s in sections for p in s.paragraphs)


# ---------------------------------------------------------------------------
# 4. 核心分析算法：把验收标准变成可复算的计算
# ---------------------------------------------------------------------------


def verify_provenance(statements: Sequence[NumberStatement],
                      result_files: Sequence[ResultFile],
                      tol: float) -> tuple[list[ProvenanceRow], list[ProvenanceRow],
                                           list[ProvenanceRow]]:
    """逐条校验数字溯源：键解析 -> 登记文件 -> 公式复算 -> 数值比对。

    返回 (全部行, 悬空行, 不符行)。悬空：键未登记；不符：登记值与复算值
    或正文值与复算值超容差不一致，或公式本身非法。逐条留痕不丢弃任何一行。
    """
    index: dict[tuple[str, str], tuple[ResultFile, MetricRecord]] = {}
    for rf in result_files:
        for metric in rf.metrics:
            index[(rf.file_id, metric.key)] = (rf, metric)

    rows: list[ProvenanceRow] = []
    dangling: list[ProvenanceRow] = []
    mismatches: list[ProvenanceRow] = []
    for st in statements:
        pair = (st.file_ref, st.metric_key)
        if pair not in index:
            row = ProvenanceRow(
                section_number=st.section_number, para_index=st.para_index,
                raw_number=st.raw_number, cited_value=st.value,
                file_ref=st.file_ref, metric_key=st.metric_key,
                source_path="", registered_value=None, recomputed_value=None,
                verdict="dangling",
                note="来源引用键未解析到任何已登记的结果文件指标",
            )
            dangling.append(row)
            rows.append(row)
            continue
        rf, metric = index[pair]
        try:
            computed = compute_formula(metric.formula)
        except FormulaError as exc:
            row = ProvenanceRow(
                section_number=st.section_number, para_index=st.para_index,
                raw_number=st.raw_number, cited_value=st.value,
                file_ref=st.file_ref, metric_key=st.metric_key,
                source_path=rf.path, registered_value=float(metric.value),
                recomputed_value=None, verdict="formula_error",
                note=f"登记公式复算失败：{exc}",
            )
            mismatches.append(row)
            rows.append(row)
            continue
        registered_ok = approx_equal(float(metric.value), computed, tol)
        cited_ok = approx_equal(st.value, computed, tol)
        if registered_ok and cited_ok:
            verdict = "matched"
            note = "登记值与正文值均等于公式复算值"
        else:
            verdict = "mismatch"
            note = ("登记值与复算值不符" if not registered_ok else
                    "正文数值与复算值不符")
        row = ProvenanceRow(
            section_number=st.section_number, para_index=st.para_index,
            raw_number=st.raw_number, cited_value=st.value,
            file_ref=st.file_ref, metric_key=st.metric_key,
            source_path=rf.path, registered_value=float(metric.value),
            recomputed_value=computed, verdict=verdict, note=note,
        )
        if verdict != "matched":
            mismatches.append(row)
        rows.append(row)
    return rows, dangling, mismatches


def analyze_separation(chapter: Chapter,
                       markers: Sequence[str]) -> dict[str, Any]:
    """结果与讨论分离：扫描结果段讨论词，并核对两类小节都存在。"""
    hits: list[ScanIssue] = []
    discussion_hits = 0
    for section in chapter.sections:
        for para_index, para in enumerate(section.paragraphs, 1):
            found = detect_discussion_markers(para, markers)
            if section.kind == "results":
                for hit in found:
                    hits.append(ScanIssue(
                        dimension="results_discussion_separation",
                        severity="error",
                        location=f"{section.number}/p{para_index}",
                        marker=hit["marker"], context=hit["context"],
                        message=(f"结果段出现讨论/推测性表述 "
                                 f"{hit['marker']!r}，违反结果讨论分离"),
                    ))
            else:
                discussion_hits += len(found)
    kinds = [s.kind for s in chapter.sections]
    return {
        "hits": [i.to_dict() for i in hits],
        "result_section_count": kinds.count("results"),
        "discussion_section_count": kinds.count("discussion"),
        "has_results": "results" in kinds,
        "has_discussion": "discussion" in kinds,
        "discussion_marker_hits": discussion_hits,
        "markers_used": list(markers),
    }


def analyze_numbering(chapter: Chapter) -> dict[str, Any]:
    """章节编号连续性：解析全部小节编号并列出断点。"""
    numbers = [s.number for s in chapter.sections]
    issues = check_numbering_continuity(numbers)
    return {
        "numbers": numbers,
        "issues": issues,
        "continuous": not issues,
    }


def analyze_terminology(chapter: Chapter,
                        terms: Sequence[Term]) -> dict[str, Any]:
    """术语一致性：扫描禁用别名并统计违规。"""
    issues = scan_terminology(chapter.sections, terms)
    canonical_present: dict[str, int] = {}
    body = chapter_paragraph_text(chapter.sections)
    for term in terms:
        canonical_present[term.canonical] = len(
            re.findall(re.escape(term.canonical), body))
    return {
        "issues": [i.to_dict() for i in issues],
        "canonical_counts": canonical_present,
        "term_count": len(terms),
        "consistent": not issues,
    }


def analyze_negative_coverage(chapter: Chapter,
                              negatives: Sequence[NegativeFinding]) -> dict[str, Any]:
    """阴性结果覆盖：登记集合与正文 [NEG:编号] 集合做程序化比对。"""
    body = chapter_paragraph_text(chapter.sections)
    tags = extract_neg_tags(body)
    counts = Counter(tags)
    present = set(counts)
    registered = {n.finding_id for n in negatives}
    rows: list[dict[str, Any]] = []
    for item in negatives:
        rows.append({
            "finding_id": item.finding_id,
            "hypothesis_id": item.hypothesis_id,
            "kind": item.kind,
            "statement": item.statement,
            "source_file": item.source_file,
            "marker": item.marker,
            "appears_in_text": item.finding_id in present,
            "occurrences": int(counts.get(item.finding_id, 0)),
        })
    return {
        "registered": sorted(registered),
        "present": sorted(present),
        "missing": sorted(registered - present),
        "unregistered_tags": sorted(present - registered),
        "rows": rows,
        "registered_count": len(registered),
        "tag_occurrences": len(tags),
        "positive_only_bias": bool(registered) and not present,
        "fully_covered": bool(registered) and not (registered - present),
    }


def analyze_hypothesis_mapping(chapter: Chapter,
                               hypotheses: Sequence[Hypothesis],
                               negatives: Sequence[NegativeFinding]) -> dict[str, Any]:
    """结果与假设编号对应：文本标记 + 小节声明 + 阴性归属双向比对。"""
    body = chapter_paragraph_text(chapter.sections)
    tagged = set(extract_hyp_tags(body))
    declared: set[str] = set()
    for section in chapter.sections:
        declared.update(section.hypothesis_ids)
    for item in negatives:
        declared.add(item.hypothesis_id)
    referenced = tagged | declared
    registered = {h.hypothesis_id for h in hypotheses}
    compare = compare_id_sets(registered, referenced)
    per_section = [
        {"number": s.number, "kind": s.kind,
         "hypothesis_ids": list(s.hypothesis_ids)}
        for s in chapter.sections
    ]
    return {
        "tagged_in_text": sorted(tagged),
        "section_declared": sorted(declared),
        "per_section": per_section,
        "comparison": compare,
        "fully_mapped": not compare["missing"] and not compare["dangling"],
    }


def analyze_table_consistency(chapter: Chapter,
                              statements: Sequence[NumberStatement]) -> dict[str, Any]:
    """表格数字与正文数字一致性：表格数值多重集须被叙述带键数值覆盖。"""
    table_values: list[dict[str, Any]] = []
    for section in chapter.sections:
        for table_index, table in enumerate(section.tables, 1):
            for value in extract_table_numbers(table):
                table_values.append({
                    "section_number": section.number,
                    "table_index": table_index,
                    "value": value,
                })
    narrative = Counter(round(st.value, 6) for st in statements)
    tables = Counter(round(item["value"], 6) for item in table_values)
    uncited = multiset_difference(tables, narrative)
    return {
        "table_values": table_values,
        "narrative_number_count": sum(narrative.values()),
        "table_number_count": len(table_values),
        "uncited_table_numbers": {format_number(k): v
                                  for k, v in sorted(uncited.items())},
        "consistent": not uncited,
    }


def collect_number_statements(chapter: Chapter,
                              cite_re: re.Pattern[str]) -> tuple[list[NumberStatement],
                                                                list[dict[str, Any]]]:
    """遍历全部小节段落，抽取带键数值陈述并检测裸数字。"""
    statements: list[NumberStatement] = []
    bare: list[dict[str, Any]] = []
    for section in chapter.sections:
        for para_index, para in enumerate(section.paragraphs, 1):
            found = extract_number_statements(
                section.number, para_index, para, cite_re)
            statements.extend(found)
            for item in find_bare_numbers(
                    para, [st.char_pos for st in found]):
                bare.append({
                    "section_number": section.number,
                    "para_index": para_index,
                    "position": item["position"],
                    "raw": item["raw"],
                    "context": item["context"],
                })
    return statements, bare


def analyze_chapter(dataset: ChapterInput, config: Mapping[str, Any],
                    cite_re: re.Pattern[str],
                    input_fingerprint: str) -> dict[str, Any]:
    """聚合全部维度，产出完整扫描报告数据结构（不含任何凭空结论）。"""
    chapter = dataset.chapter
    markers = tuple(config["discussion_markers"])
    tol = float(config["abs_tolerance"])

    statements, bare = collect_number_statements(chapter, cite_re)
    rows, dangling, mismatches = verify_provenance(
        statements, dataset.result_files, tol)
    separation = analyze_separation(chapter, markers)
    numbering = analyze_numbering(chapter)
    terminology = analyze_terminology(chapter, dataset.terminology)
    negative = analyze_negative_coverage(chapter, dataset.negative_results)
    hypothesis = analyze_hypothesis_mapping(
        chapter, dataset.hypotheses, dataset.negative_results)
    tables = analyze_table_consistency(chapter, statements)

    issues: list[dict[str, Any]] = []
    issues.extend(separation["hits"])
    for item in numbering["issues"]:
        issues.append({
            "dimension": "section_numbering", "severity": "error",
            "location": str(item.get("number", "")),
            "marker": str(item.get("kind", "")),
            "context": str(item.get("number", "")),
            "message": str(item.get("message", "")),
        })
    issues.extend(terminology["issues"])
    for item in bare:
        issues.append({
            "dimension": "number_source_keys", "severity": "error",
            "location": f"{item['section_number']}/p{item['para_index']}",
            "marker": item["raw"], "context": item["context"],
            "message": "正文数值未带来源引用键（裸数字）",
        })
    for row in dangling:
        issues.append({
            "dimension": "number_recompute", "severity": "error",
            "location": f"{row.section_number}/p{row.para_index}",
            "marker": f"{row.file_ref}:{row.metric_key}",
            "context": row.raw_number,
            "message": "来源引用键悬空，未解析到结果文件登记",
        })
    for row in mismatches:
        issues.append({
            "dimension": "number_recompute", "severity": "error",
            "location": f"{row.section_number}/p{row.para_index}",
            "marker": f"{row.file_ref}:{row.metric_key}",
            "context": row.raw_number,
            "message": f"数值溯源不符：{row.note}",
        })
    for missing in negative["missing"]:
        issues.append({
            "dimension": "negative_coverage", "severity": "error",
            "location": "chapter", "marker": missing,
            "context": "negative_results 登记清单",
            "message": f"登记的阴性结果 {missing} 未出现在正文",
        })
    for value, count in tables["uncited_table_numbers"].items():
        issues.append({
            "dimension": "table_narrative_consistency", "severity": "error",
            "location": "tables", "marker": value,
            "context": f"超出叙述覆盖 {count} 次",
            "message": "表格数字未在正文带键数值中找到对应",
        })
    for missing in hypothesis["comparison"]["missing"]:
        issues.append({
            "dimension": "hypothesis_mapping", "severity": "error",
            "location": "chapter", "marker": missing,
            "context": "hypotheses 登记清单",
            "message": f"登记的假设 {missing} 未在结果中建立对应",
        })
    for dangling_id in hypothesis["comparison"]["dangling"]:
        issues.append({
            "dimension": "hypothesis_mapping", "severity": "error",
            "location": "chapter", "marker": dangling_id,
            "context": "正文/小节声明的假设引用",
            "message": f"引用了未登记的假设 {dangling_id}",
        })

    distribution = summarize_values([st.value for st in statements])
    summary = {
        "section_count": len(chapter.sections),
        "result_section_count": separation["result_section_count"],
        "discussion_section_count": separation["discussion_section_count"],
        "number_statement_count": len(statements),
        "bare_number_count": len(bare),
        "dangling_key_count": len(dangling),
        "mismatch_count": len(mismatches),
        "matched_count": sum(1 for r in rows if r.verdict == "matched"),
        "negative_registered": negative["registered_count"],
        "negative_missing": len(negative["missing"]),
        "table_number_count": tables["table_number_count"],
        "uncited_table_number_count": sum(tables["uncited_table_numbers"].values()),
        "hypothesis_missing": len(hypothesis["comparison"]["missing"]),
        "hypothesis_dangling": len(hypothesis["comparison"]["dangling"]),
        "numbering_issue_count": len(numbering["issues"]),
        "terminology_issue_count": len(terminology["issues"]),
        "discussion_marker_hits_in_results": len(separation["hits"]),
        "issue_total": len(issues),
    }
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "version_tag": dataset.version_tag,
        "input_fingerprint": input_fingerprint,
        "data_origin": chapter.data_origin,
        "notice": chapter.notice,
        "description": dataset.description,
        "config": {
            "abs_tolerance": tol,
            "cite_gap_max_chars": int(config["cite_gap_max_chars"]),
            "discussion_marker_count": len(markers),
        },
        "sections": [s.to_dict() for s in chapter.sections],
        "result_files": [f.to_dict() for f in dataset.result_files],
        "negative_results": [n.to_dict() for n in dataset.negative_results],
        "hypotheses": [h.to_dict() for h in dataset.hypotheses],
        "terminology": [t.to_dict() for t in dataset.terminology],
        "number_statements": [st.to_dict() for st in statements],
        "bare_numbers": bare,
        "provenance_rows": [r.to_dict() for r in rows],
        "dangling_rows": [r.to_dict() for r in dangling],
        "mismatch_rows": [r.to_dict() for r in mismatches],
        "separation": separation,
        "numbering": numbering,
        "terminology_check": terminology,
        "negative_coverage": negative,
        "hypothesis_mapping": hypothesis,
        "table_consistency": tables,
        "value_distribution": distribution,
        "issues": issues,
        "summary": summary,
        "dimensions": list(SCAN_DIMENSIONS),
    }


# ---------------------------------------------------------------------------
# 5. 输入装载（数据血缘：require_input + 可选上游探测）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any, raw: Mapping[str, Any]) -> dict[str, Any]:
    """方法学参数默认值可由 ctx.config_value() 覆盖，输入 scan_settings 补充。"""
    settings = raw.get("scan_settings") or {}
    tol = float(ctx.config_value(
        "results_abs_tolerance",
        settings.get("abs_tolerance", DEFAULT_ABS_TOL)))
    gap = int(ctx.config_value(
        "results_cite_gap_max_chars",
        settings.get("cite_gap_max_chars", DEFAULT_CITE_GAP_CHARS)))
    override = ctx.config_value("results_discussion_markers", None)
    if override:
        markers = tuple(str(x) for x in override)
    else:
        markers = tuple(DEFAULT_DISCUSSION_MARKERS)
    extra = tuple(str(x) for x in (settings.get("extra_discussion_markers") or ()))
    markers = tuple(dict.fromkeys(markers + extra))
    if not (0.0 < tol < 1.0):
        raise ChapterSchemaError(f"abs_tolerance 须在 (0,1)，收到 {tol!r}")
    if not (0 <= gap <= MAX_CITE_GAP_CHARS):
        raise ChapterSchemaError(
            f"cite_gap_max_chars 须在 0..{MAX_CITE_GAP_CHARS}，收到 {gap!r}")
    for marker in markers:
        if not str(marker).strip():
            raise ChapterSchemaError("讨论标记词不能为空字符串")
    return {
        "abs_tolerance": tol,
        "cite_gap_max_chars": gap,
        "discussion_markers": markers,
    }


def _require_object(raw: Any, where: str) -> Mapping[str, Any]:
    """输入节点必须是对象，否则抛 ChapterSchemaError（不静默兜底）。"""
    if not isinstance(raw, Mapping):
        raise ChapterSchemaError(f"{where} 必须是对象，收到 {type(raw).__name__}")
    return raw


def _require_list(raw: Any, where: str) -> list[Any]:
    """输入节点必须是列表，否则抛 ChapterSchemaError。"""
    if not isinstance(raw, (list, tuple)):
        raise ChapterSchemaError(f"{where} 必须是数组，收到 {type(raw).__name__}")
    return list(raw)


def _validate_chapter_input(dataset: ChapterInput) -> None:
    """逐字段校验装载结果，结构不合规即阻塞（缺字段、枚举错、键重复）。"""
    if not dataset.chapter.sections:
        raise ChapterSchemaError("结果章节至少需要一个小节")
    file_ids: set[str] = set()
    for rf in dataset.result_files:
        if not FILE_ID_RE.match(rf.file_id):
            raise ChapterSchemaError(f"非法结果文件登记编号 {rf.file_id!r}")
        if rf.file_id in file_ids:
            raise ChapterSchemaError(f"结果文件登记编号重复 {rf.file_id!r}")
        file_ids.add(rf.file_id)
        if not rf.path.strip():
            raise ChapterSchemaError(f"结果文件 {rf.file_id} 缺具体路径")
        keys: set[str] = set()
        for metric in rf.metrics:
            if not METRIC_KEY_RE.match(metric.key):
                raise ChapterSchemaError(f"非法指标键 {metric.key!r}")
            if metric.key in keys:
                raise ChapterSchemaError(
                    f"结果文件 {rf.file_id} 指标键重复 {metric.key!r}")
            keys.add(metric.key)
    section_numbers: set[str] = set()
    for section in dataset.chapter.sections:
        if section.kind not in SECTION_KINDS:
            raise ChapterSchemaError(f"小节 {section.number} kind 非法 {section.kind!r}")
        parse_section_number(section.number)
        if section.number in section_numbers:
            raise ChapterSchemaError(f"小节编号重复 {section.number!r}")
        section_numbers.add(section.number)
        if not section.paragraphs:
            raise ChapterSchemaError(f"小节 {section.number} 无段落正文")
    registered_hyp = {h.hypothesis_id for h in dataset.hypotheses}
    for item in dataset.negative_results:
        if item.kind not in NEGATIVE_KINDS:
            raise ChapterSchemaError(f"阴性结果 {item.finding_id} kind 非法 {item.kind!r}")
        if item.hypothesis_id not in registered_hyp:
            raise ChapterSchemaError(
                f"阴性结果 {item.finding_id} 引用未登记假设 {item.hypothesis_id!r}")
    if not file_ids:
        raise ChapterSchemaError("结果文件登记为空，数字无法回溯")
    if not dataset.negative_results:
        raise ChapterSchemaError("阴性结果清单为空，无法校验阴性呈现")


def load_chapter_input(ctx: Any, config: Mapping[str, Any]) -> ChapterInput:
    """用 ctx.require_input 装载 067_input.json 并做结构校验。

    real 模式读 inputs/，selftest 模式读 selftest_inputs/；缺输入由框架
    抛 EvidenceError 阻塞，本函数绝不返回兜底数据。
    """
    raw = _require_object(
        ctx.require_input(INPUT_NAME, kind="json"), INPUT_NAME)
    chapter_raw = _require_object(raw.get("chapter"), "chapter")
    version_tag = str(raw.get("version_tag", "")).strip()
    notice = str(raw.get("notice", "")).strip()
    origin = ""
    for record in ctx.data_origins:
        if record.get("name") == INPUT_NAME:
            origin = str(record.get("origin", ""))
            break
    sections = [
        Section.from_dict(_require_object(s, "chapter.sections[]"))
        for s in _require_list(chapter_raw.get("sections"), "chapter.sections")
    ]
    dataset = ChapterInput(
        chapter=Chapter(
            title=str(chapter_raw.get("title", "")).strip(),
            version_tag=version_tag,
            sections=sections,
            data_origin=origin,
            notice=notice,
        ),
        result_files=[
            ResultFile.from_dict(_require_object(f, "result_files[]"))
            for f in _require_list(raw.get("result_files"), "result_files")
        ],
        negative_results=[
            NegativeFinding.from_dict(_require_object(n, "negative_results[]"))
            for n in _require_list(raw.get("negative_results"), "negative_results")
        ],
        hypotheses=[
            Hypothesis.from_dict(_require_object(h, "hypotheses[]"))
            for h in _require_list(raw.get("hypotheses"), "hypotheses")
        ],
        terminology=[
            Term.from_dict(_require_object(t, "terminology[]"))
            for t in _require_list(raw.get("terminology"), "terminology")
        ],
        scan_settings=dict(raw.get("scan_settings") or {}),
        description=str(raw.get("description", "")).strip(),
        version_tag=version_tag,
    )
    _validate_chapter_input(dataset)
    return dataset


def probe_upstream(ctx: Any, num: int = UPSTREAM_PROBE_NUM) -> dict[str, Any]:
    """可选读取上游产物，缺失不作失败，只如实记录可用性与指纹。"""
    info: dict[str, Any] = {
        "step": int(num), "available": False, "sha256": "",
        "file_count": 0, "note": "上游缺失不作失败，仅如实登记",
    }
    view = ctx.upstream(int(num), optional=True)
    if view is None:
        return info
    base = view.path
    files = sorted(
        (p for p in (base.rglob("*") if base.is_dir() else [base])
         if p.is_file()),
        key=lambda p: str(p),
    )
    digest = io.sha256_bytes(
        "".join(io.sha256_file(p) for p in files).encode("ascii")
    ) if files else ""
    info.update(available=True, sha256=digest, file_count=len(files),
                note="上游产物纳入数据血缘（只读）")
    return info


# ---------------------------------------------------------------------------
# 6. 产物渲染：Markdown 主产物 + JSON/CSV 数字溯源表 + 阴性清单 + 扫描报告
# ---------------------------------------------------------------------------


def render_number_provenance_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把溯源行渲染成 CSV/JSON 可用的扁平字典列表。"""
    rows: list[dict[str, Any]] = []
    for raw in report["provenance_rows"]:
        record = ProvenanceRow.from_dict(raw)
        rows.append({
            "section_number": record.section_number,
            "para_index": record.para_index,
            "raw_number": record.raw_number,
            "cited_value": format_number(record.cited_value),
            "file_ref": record.file_ref,
            "metric_key": record.metric_key,
            "source_path": record.source_path,
            "registered_value": ("" if record.registered_value is None
                                 else format_number(record.registered_value)),
            "recomputed_value": ("" if record.recomputed_value is None
                                 else format_number(record.recomputed_value)),
            "verdict": record.verdict,
            "note": record.note,
        })
    return rows


def render_negative_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把阴性清单渲染成逐条留痕的字典列表。"""
    return [dict(row) for row in report["negative_coverage"]["rows"]]


def render_scan_issue_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """把扫描违规渲染成扁平字典列表（供报告表使用）。"""
    rows: list[dict[str, Any]] = []
    for issue in report["issues"]:
        rows.append({
            "dimension": issue.get("dimension", ""),
            "severity": issue.get("severity", ""),
            "location": issue.get("location", ""),
            "marker": issue.get("marker", ""),
            "context": issue.get("context", ""),
            "message": issue.get("message", ""),
        })
    return rows


def render_chapter_payload(report: Mapping[str, Any]) -> dict[str, Any]:
    """结构化章节 JSON：全部来自真实装载与计算，不补写内容。"""
    return {
        "step": report["step"], "slug": report["slug"],
        "version_tag": report["version_tag"],
        "input_fingerprint": report["input_fingerprint"],
        "data_origin": report["data_origin"], "notice": report["notice"],
        "title": report["sections"][0]["number"] if report["sections"] else "",
        "sections": report["sections"],
        "result_files": report["result_files"],
        "negative_results": report["negative_results"],
        "hypotheses": report["hypotheses"],
        "terminology": report["terminology"],
        "summary": report["summary"],
    }


def render_provenance_payload(report: Mapping[str, Any]) -> dict[str, Any]:
    """数字溯源 JSON：口径、容差、逐条留痕与分布摘要。"""
    return {
        "step": report["step"],
        "citation_convention": "数值 + [@文件登记编号:指标键]",
        "recompute_convention": (
            "每个数值由登记公式 compute_formula() 真实复算，"
            "登记值与正文值均须在容差内等于复算值；literal 为逐字匹配登记值"),
        "abs_tolerance": report["config"]["abs_tolerance"],
        "statement_count": report["summary"]["number_statement_count"],
        "matched_count": report["summary"]["matched_count"],
        "dangling_count": report["summary"]["dangling_key_count"],
        "mismatch_count": report["summary"]["mismatch_count"],
        "bare_number_count": report["summary"]["bare_number_count"],
        "value_distribution": report["value_distribution"],
        "rows": render_number_provenance_rows(report),
    }


def render_negative_payload(report: Mapping[str, Any]) -> dict[str, Any]:
    """阴性清单 JSON：登记集合、正文集合、遗漏项与逐条状态。"""
    coverage = report["negative_coverage"]
    return {
        "step": report["step"],
        "convention": "登记的阴性结果须全部以 [NEG:编号] 出现在正文；禁止只报阳性",
        "registered_count": coverage["registered_count"],
        "tag_occurrences": coverage["tag_occurrences"],
        "missing": coverage["missing"],
        "unregistered_tags": coverage["unregistered_tags"],
        "positive_only_bias": coverage["positive_only_bias"],
        "fully_covered": coverage["fully_covered"],
        "rows": render_negative_rows(report),
    }


def render_scan_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """扫描报告 JSON：聚合全部维度、命中明细与汇总计数。"""
    return {
        "step": report["step"], "slug": report["slug"],
        "spec_acceptance": report["spec_acceptance"],
        "version_tag": report["version_tag"],
        "input_fingerprint": report["input_fingerprint"],
        "dimensions": report["dimensions"],
        "config": report["config"],
        "separation": report["separation"],
        "numbering": report["numbering"],
        "terminology_check": report["terminology_check"],
        "negative_coverage": report["negative_coverage"],
        "hypothesis_mapping": report["hypothesis_mapping"],
        "table_consistency": report["table_consistency"],
        "bare_numbers": report["bare_numbers"],
        "dangling_rows": report["dangling_rows"],
        "mismatch_rows": report["mismatch_rows"],
        "issues": report["issues"],
        "summary": report["summary"],
    }


def render_version_fingerprint(version_tag: str, input_fingerprint: str,
                               main_artifact_sha256: str,
                               structured: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """版本指纹 JSON：输入指纹、主产物指纹与结构化产物 SHA-256 清单。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "version_tag": version_tag,
        "algorithm": "SHA-256 (hex)",
        "input_fingerprint": input_fingerprint,
        "main_artifact": ARTIFACT_MD,
        "main_artifact_sha256": main_artifact_sha256,
        "structured_artifacts": [dict(item) for item in structured],
        "generated_at": io.utc_now_iso(),
    }


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """自测记录 JSON：逐条用例结果与通过数。"""
    return {
        "total": len(cases),
        "passed": sum(1 for c in cases if c.get("passed")),
        "cases": [dict(c) for c in cases],
    }


def render_verification_payload(report: Mapping[str, Any],
                                checks: Sequence[Check],
                                fingerprint: Mapping[str, Any],
                                data_origins: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """核验记录 JSON：断言逐条结果、扫描摘要、指纹与数据血缘。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "criteria": spec_of(STEP_NUM).acceptance,
        "check_total": len(checks),
        "check_passed": sum(1 for c in checks if c.passed),
        "checks": [c.as_dict() for c in checks],
        "summary": report["summary"],
        "fingerprint": dict(fingerprint),
        "data_origins": [dict(o) for o in data_origins],
        "statement": ("本步只做结果章节结构校验、数字溯源复算与集合比对；"
                      "不代写研究结论，不隐藏阴性结果，不把格式校验说成已查证"),
    }


def render_check_table(checks: Sequence[Check]) -> str:
    """把验收断言渲染成 Markdown 表（不补写任何结论文字）。"""
    return io.markdown_table(
        ["断言", "通过", "依据", "证据文件"],
        [[c.name, "是" if c.passed else "否", c.detail, c.evidence]
         for c in checks],
    )


def render_markdown(report: Mapping[str, Any],
                    checks: Sequence[Check]) -> str:
    """渲染 Markdown 主产物：章节稿 + 溯源摘要 + 阴性清单 + 扫描报告 + 断言表。"""
    summary = report["summary"]
    coverage = report["negative_coverage"]
    lines: list[str] = []
    lines.append(f"# {spec_of(STEP_NUM).number} {SLUG} · 结果章节")
    lines.append("")
    lines.append("> 本文件由步骤 067 依据 067_input.json 的真实登记内容渲染；"
                 "章节正文原样保留，程序不代写研究结论。")
    lines.append("")
    lines.append("## 元信息")
    lines.append("")
    lines.append(io.markdown_table(
        ["字段", "值"],
        [["步骤", f"{STEP_NUM}/100"],
         ["职责", report["spec_duty"]],
         ["验收标准", report["spec_acceptance"]],
         ["版本标签", report["version_tag"]],
         ["输入指纹(SHA-256)", report["input_fingerprint"]],
         ["数据来源", report["data_origin"]],
         ["材料声明", report["notice"]],
         ["数值容差", str(report["config"]["abs_tolerance"])],
         ["讨论标记词数", str(report["config"]["discussion_marker_count"])]],
    ))
    lines.append("## 结果章节稿")
    lines.append("")
    lines.append(f"### {report['sections'][0]['number'] if report['sections'] else ''} "
                 "（章节正文，结果段只陈述数字与事实）")
    lines.append("")
    for section in report["sections"]:
        lines.append(f"#### {section['number']} {section['heading']} "
                     f"[{section['kind']}]")
        lines.append("")
        if section["hypothesis_ids"]:
            lines.append("对应假设编号：" + ", ".join(section["hypothesis_ids"]))
            lines.append("")
        for para in section["paragraphs"]:
            lines.append(para)
            lines.append("")
        for table in section["tables"]:
            lines.append(table)
            lines.append("")
    lines.append("## 数字溯源摘要")
    lines.append("")
    lines.append(io.markdown_table(
        ["项目", "数量"],
        [["带来源键的数值陈述", summary["number_statement_count"]],
         ["复算匹配(matched)", summary["matched_count"]],
         ["悬空引用键", summary["dangling_key_count"]],
         ["数值不符", summary["mismatch_count"]],
         ["无键裸数字", summary["bare_number_count"]],
         ["表格数字", summary["table_number_count"]]],
    ))
    provenance_rows = render_number_provenance_rows(report)
    lines.append(io.markdown_table(
        ["小节/段", "数值", "来源键", "结果文件", "登记值", "复算值", "判定"],
        [[f"{r['section_number']}/p{r['para_index']}", r["raw_number"],
          f"{r['file_ref']}:{r['metric_key']}", r["source_path"],
          r["registered_value"], r["recomputed_value"], r["verdict"]]
         for r in provenance_rows],
    ))
    lines.append("## 阴性结果清单（同样呈现）")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "假设", "类型", "陈述", "来源文件", "正文出现", "出现次数"],
        [[r["finding_id"], r["hypothesis_id"], r["kind"], r["statement"],
          r["source_file"], "是" if r["appears_in_text"] else "否",
          r["occurrences"]]
         for r in coverage["rows"]],
    ))
    lines.append(f"登记 {coverage['registered_count']} 条，正文标记 "
                 f"{coverage['tag_occurrences']} 处，遗漏 "
                 f"{len(coverage['missing'])} 条；"
                 f"遗漏项：{coverage['missing']}。")
    lines.append("")
    lines.append("## 扫描报告摘要")
    lines.append("")
    lines.append(io.markdown_table(
        ["维度", "计数"],
        [["结果段讨论词命中", summary["discussion_marker_hits_in_results"]],
         ["章节编号断点", summary["numbering_issue_count"]],
         ["术语违规", summary["terminology_issue_count"]],
         ["表格未覆盖数字", summary["uncited_table_number_count"]],
         ["假设遗漏", summary["hypothesis_missing"]],
         ["假设悬空", summary["hypothesis_dangling"]],
         ["阴性遗漏", summary["negative_missing"]],
         ["违规合计", summary["issue_total"]]],
    ))
    issue_rows = render_scan_issue_rows(report)
    if issue_rows:
        lines.append(io.markdown_table(
            ["维度", "级别", "位置", "命中", "说明"],
            [[r["dimension"], r["severity"], r["location"], r["marker"],
              r["message"]] for r in issue_rows],
        ))
    else:
        lines.append("本次扫描未发现违规项。")
        lines.append("")
    lines.append("## 验收断言逐条结果")
    lines.append("")
    lines.append(render_check_table(checks))
    lines.append("## 版本指纹与口径说明")
    lines.append("")
    lines.append(f"- 版本标签：`{report['version_tag']}`；输入指纹："
                 f"`{report['input_fingerprint']}`。")
    lines.append("- 数字溯源采用公式真实复算（ratio/diff/sum/mean/percent/"
                 "count/product/literal）与绝对容差比对，逐条留痕于 "
                 "`067_number_provenance.csv`。")
    lines.append("- 结果与讨论分离由结果段讨论/推测性表述扫描判定；"
                 "阴性结果由登记集合与正文 [NEG:编号] 集合比对判定。")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的材料，"
                 "其产物不是科研结论，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求研究者录入的材料；缺输入时步骤被阻塞，"
                 "程序不生成任何替代内容。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 7. 独立确定性自测（≥40 用例；不依赖外部文件或网络）
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条自测用例；数值型可给绝对容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def _expect_raises(call: Any, exc_type: type[BaseException]) -> bool:
    """断言某个调用抛出指定异常类型。"""
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


def _sample_metric() -> MetricRecord:
    return MetricRecord(key="acc", value=0.72,
                        formula={"op": "ratio", "numerator": 72,
                                 "denominator": 100},
                        unit="", note="sample")


def _sample_result_file() -> ResultFile:
    return ResultFile(file_id="RF1", path="058_x/outputs/metrics.json",
                      sha256="abc", note="sample",
                      metrics=[_sample_metric(),
                               MetricRecord(key="gain", value=0.14,
                                            formula={"op": "diff",
                                                     "left": 0.86,
                                                     "right": 0.72})])


def _sample_section() -> Section:
    return Section(number="3.1", heading="总体", kind="results",
                   hypothesis_ids=["H1"],
                   paragraphs=["准确率为 0.720 [@RF1:acc]。"],
                   tables=["| 指标 | 值 |\n|---|---|\n| 准确率 | 0.720 |"])


def _sample_terms() -> list[Term]:
    return [Term(canonical="准确率", forbidden_aliases=["正确率", "准确度"]),
            Term(canonical="评测集", forbidden_aliases=["测试集", "验证集"])]


def _sample_dataset() -> ChapterInput:
    chapter = Chapter(title="第 3 章 结果", version_tag="V1",
                      sections=[_sample_section(),
                                Section(number="4", heading="讨论",
                                        kind="discussion",
                                        paragraphs=["上述数值可能存在其他解释。"],
                                        tables=[])],
                      data_origin="SYNTHETIC_SELFTEST", notice="N")
    return ChapterInput(
        chapter=chapter,
        result_files=[_sample_result_file()],
        negative_results=[NegativeFinding(
            finding_id="N1", hypothesis_id="H1",
            kind="no_significant_difference", statement="差异未达显著",
            source_file="RF1", marker="NEG:N1")],
        hypotheses=[Hypothesis("H1", "示例陈述")],
        terminology=_sample_terms(),
        scan_settings={"abs_tolerance": 1e-6},
        description="sample", version_tag="V1",
    )


def self_test() -> list[dict[str, Any]]:
    """不依赖任何外部文件或网络的确定性测试；覆盖本模块全部关键函数。

    含已知参考值断言：编辑距离、正态 CDF 分位、SHA-256、公式结果、
    分位数、正则解析与全部 dataclass 的 JSON 往返一致。
    """
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MD))
    cases.append(_case("spec_acceptance_nonempty",
                       bool(spec_of(STEP_NUM).acceptance), True))
    cases.append(_case("section_kinds_frozen",
                       SECTION_KINDS == frozenset({"results", "discussion"}),
                       True))

    # --- 文本与数值解析 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("  a   b\n c "), "a b c"))
    cases.append(_case("fold_unicode", fold_unicode("Likely"),
                       "likely"))
    cases.append(_case("normalize_term", normalize_term("  评测 集 "),
                       "评测 集"))
    cases.append(_case("parse_number_decimal", parse_number("0.720"), 0.72))
    cases.append(_case("parse_number_integer", parse_number("21"), 21.0))
    cases.append(_case("parse_number_negative", parse_number("-0.5"), -0.5))
    cases.append(_case("parse_number_percent", parse_number("87%"), 87.0))
    cases.append(_case("parse_number_comma", parse_number("1,234.5"),
                       1234.5))
    cases.append(_case("parse_number_empty_raises",
                       _expect_raises(lambda: parse_number(""), ProvenanceError),
                       True))
    cases.append(_case("approx_equal_true", approx_equal(0.14, 0.1399999), True))
    cases.append(_case("approx_equal_false", approx_equal(0.14, 0.15), False))
    cases.append(_case("format_number", format_number(0.720), "0.72"))

    # --- 已知参考值：编辑距离 / 正态 CDF / 分位数 / SHA-256 ---
    cases.append(_case("levenshtein_reference",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_identical",
                       levenshtein("abc", "abc"), 0))
    cases.append(_case("levenshtein_empty",
                       levenshtein("", "abc"), 3))
    cases.append(_case("normal_cdf_reference",
                       normal_cdf(1.96), 0.9750021, tolerance=1e-5))
    cases.append(_case("normal_cdf_zero", normal_cdf(0.0), 0.5,
                       tolerance=1e-9))
    cases.append(_case("percentile_median",
                       percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("percentile_quarter",
                       percentile([1, 2, 3, 4], 0.25), 1.75))
    cases.append(_case("percentile_min", percentile([1, 2, 3], 0.0), 1.0))
    cases.append(_case("percentile_empty_raises",
                       _expect_raises(lambda: percentile([], 0.5), FormulaError),
                       True))
    cases.append(_case("sha256_reference",
                       sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_canonical_order_independent",
                       sha256_canonical({"a": 1, "b": 2})
                       == sha256_canonical({"b": 2, "a": 1}), True))
    cases.append(_case("summarize_values_median",
                       summarize_values([1, 2, 3, 4])["median"], 2.5))

    # --- 公式真实复算 ---
    cases.append(_case("formula_ratio",
                       compute_formula({"op": "ratio", "numerator": 72,
                                        "denominator": 100}), 0.72))
    cases.append(_case("formula_diff",
                       compute_formula({"op": "diff", "left": 0.86,
                                        "right": 0.72}), 0.14,
                       tolerance=1e-9))
    cases.append(_case("formula_sum",
                       compute_formula({"op": "sum", "items": [5, 7]}), 12.0))
    cases.append(_case("formula_mean",
                       compute_formula({"op": "mean", "items": [2, 4, 6]}), 4.0))
    cases.append(_case("formula_percent",
                       compute_formula({"op": "percent", "numerator": 41,
                                        "denominator": 100}), 41.0))
    cases.append(_case("formula_count",
                       compute_formula({"op": "count",
                                        "items": [1, 2, 3]}), 3.0))
    cases.append(_case("formula_product",
                       compute_formula({"op": "product",
                                        "items": [2, 3, 4]}), 24.0))
    cases.append(_case("formula_literal",
                       compute_formula({"op": "literal", "value": 0.41}), 0.41))
    cases.append(_case("formula_divzero_raises",
                       _expect_raises(
                           lambda: compute_formula({"op": "ratio",
                                                    "numerator": 1,
                                                    "denominator": 0}),
                           FormulaError), True))
    cases.append(_case("formula_unknown_op_raises",
                       _expect_raises(
                           lambda: compute_formula({"op": "unknown"}),
                           FormulaError), True))
    cases.append(_case("formula_empty_mean_raises",
                       _expect_raises(
                           lambda: compute_formula({"op": "mean", "items": []}),
                           FormulaError), True))

    # --- 引用键 / 正则 / 标记 ---
    cases.append(_case("parse_cite_key",
                       parse_cite_key("RF1:baseline_acc"),
                       ("RF1", "baseline_acc")))
    cases.append(_case("parse_cite_key_bad_raises",
                       _expect_raises(lambda: parse_cite_key("RF1"),
                                      CitationError), True))
    sample_cite = ("针对假设 @H1，准确率 0.720 [@RF1:acc]，"
                   "差值 0.140 [@RF1:gain]；阳性 12 例 [@RF2:count]。")
    found = extract_number_statements("3.1", 1, sample_cite, CITE_RE)
    cases.append(_case("cite_re_statement_count", len(found), 3))
    cases.append(_case("cite_re_first_file", found[0].file_ref, "RF1"))
    cases.append(_case("cite_re_with_unit_gap", found[2].metric_key, "count"))
    cases.append(_case("bare_numbers_clean",
                       len(find_bare_numbers(sample_cite,
                                             [s.char_pos for s in found])), 0))
    cases.append(_case("bare_numbers_detected",
                       len(find_bare_numbers("裸数 3.5 出现", [])), 1))
    cases.append(_case("cite_re_custom_gap",
                       len(extract_number_statements(
                           "3.1", 1, "值 7 [@RF1:k]", build_cite_re(8))), 1))
    cases.append(_case("extract_neg_tags",
                       extract_neg_tags("[NEG:N1] 与 [NEG:N2]"),
                       ["N1", "N2"]))
    cases.append(_case("extract_hyp_tags",
                       extract_hyp_tags("@H1 与 @H2"), ["H1", "H2"]))

    # --- 讨论词 / 编号 / 术语 / 表格 / 集合 ---
    cases.append(_case("discussion_marker_hit",
                       len(detect_discussion_markers(
                           "这可能受分布影响", DEFAULT_DISCUSSION_MARKERS)), 1))
    cases.append(_case("discussion_marker_clean",
                       len(detect_discussion_markers(
                           "准确率为 0.720 [@RF1:acc]。",
                           DEFAULT_DISCUSSION_MARKERS)), 0))
    cases.append(_case("parse_section_number",
                       parse_section_number("3.2"), (3, 2)))
    cases.append(_case("parse_section_number_top",
                       parse_section_number("4"), (4,)))
    cases.append(_case("parse_section_number_bad_raises",
                       _expect_raises(lambda: parse_section_number("3.x"),
                                      NumberingError), True))
    cases.append(_case("numbering_continuous",
                       check_numbering_continuity(["3.1", "3.2", "3.3", "4"]),
                       []))
    cases.append(_case("numbering_gap_detected",
                       bool(check_numbering_continuity(["3.1", "3.3"])), True))
    cases.append(_case("numbering_duplicate_detected",
                       bool(check_numbering_continuity(["3.1", "3.1"])), True))
    cases.append(_case("terminology_hit",
                       len(scan_terminology(
                           [Section("3.1", "x", "results", paragraphs=["正确率较高"])],
                           _sample_terms())), 1))
    cases.append(_case("terminology_clean",
                       len(scan_terminology([_sample_section()], _sample_terms())),
                       0))
    cases.append(_case("nearest_canonical",
                       nearest_canonical("正确率", _sample_terms()), "准确率"))
    cases.append(_case("extract_table_numbers",
                       extract_table_numbers(
                           "| 指标 | 值 |\n|---|---|\n| 准确率 | 0.720 |"),
                       [0.72]))
    cases.append(_case("multiset_difference",
                       multiset_difference(Counter({12: 1, 9: 2}),
                                           Counter({12: 1, 9: 1})),
                       {9.0: 1}))
    compare = compare_id_sets(["H1", "H2"], ["H1", "H3"])
    cases.append(_case("compare_id_sets_missing",
                       compare["missing"], ["H2"]))
    cases.append(_case("compare_id_sets_dangling",
                       compare["dangling"], ["H3"]))

    # --- 溯源复算 ---
    st_good = NumberStatement("3.1", 1, "0.720", 0.72, "RF1", "acc", 0)
    st_dangling = NumberStatement("3.1", 2, "9.9", 9.9, "RF9", "missing", 0)
    st_bad = NumberStatement("3.2", 1, "0.999", 0.999, "RF1", "acc", 0)
    rows, dangling, mismatches = verify_provenance(
        [st_good, st_dangling, st_bad], [_sample_result_file()], 1e-6)
    cases.append(_case("provenance_row_count", len(rows), 3))
    cases.append(_case("provenance_matched", rows[0].verdict, "matched"))
    cases.append(_case("provenance_dangling", dangling[0].verdict, "dangling"))
    cases.append(_case("provenance_mismatch", mismatches[0].verdict, "mismatch"))
    cases.append(_case("provenance_source_path", rows[0].source_path,
                       "058_x/outputs/metrics.json"))

    # --- dataclass JSON 往返一致 ---
    cases.append(_case("roundtrip_metric",
                       MetricRecord.from_dict(_sample_metric().to_dict()).to_dict()
                       == _sample_metric().to_dict(), True))
    cases.append(_case("roundtrip_result_file",
                       ResultFile.from_dict(_sample_result_file().to_dict()).to_dict()
                       == _sample_result_file().to_dict(), True))
    cases.append(_case("roundtrip_section",
                       Section.from_dict(_sample_section().to_dict()).to_dict()
                       == _sample_section().to_dict(), True))
    cases.append(_case("roundtrip_term",
                       Term.from_dict(_sample_terms()[0].to_dict()).to_dict()
                       == _sample_terms()[0].to_dict(), True))
    cases.append(_case("roundtrip_hypothesis",
                       Hypothesis.from_dict(Hypothesis("H2", "s").to_dict()).to_dict()
                       == Hypothesis("H2", "s").to_dict(), True))
    neg = NegativeFinding("N1", "H2", "no_significant_difference", "差异未达显著",
                          "RF3", "NEG:N1")
    cases.append(_case("roundtrip_negative",
                       NegativeFinding.from_dict(neg.to_dict()).to_dict()
                       == neg.to_dict(), True))
    cases.append(_case("roundtrip_number_statement",
                       NumberStatement.from_dict(st_good.to_dict()).to_dict()
                       == st_good.to_dict(), True))
    issue = ScanIssue("terminology_consistency", "error", "3.1/p1",
                      "正确率", "ctx", "msg")
    cases.append(_case("roundtrip_scan_issue",
                       ScanIssue.from_dict(issue.to_dict()).to_dict()
                       == issue.to_dict(), True))
    prow = ProvenanceRow("3.1", 1, "0.720", 0.72, "RF1", "acc",
                         "p.json", 0.72, 0.72, "matched", "ok")
    cases.append(_case("roundtrip_provenance_row",
                       ProvenanceRow.from_dict(prow.to_dict()).to_dict()
                       == prow.to_dict(), True))
    chapter = _sample_dataset().chapter
    cases.append(_case("roundtrip_chapter",
                       Chapter.from_dict(chapter.to_dict()).to_dict()
                       == chapter.to_dict(), True))
    dataset = _sample_dataset()
    cases.append(_case("roundtrip_chapter_input",
                       ChapterInput.from_dict(dataset.to_dict()).to_dict()
                       == dataset.to_dict(), True))

    # --- 渲染与聚合 ---
    report = analyze_chapter(dataset, {
        "abs_tolerance": 1e-6, "cite_gap_max_chars": 24,
        "discussion_markers": DEFAULT_DISCUSSION_MARKERS,
    }, CITE_RE, "fp-sample")
    cases.append(_case("analyze_summary_keys",
                       "issue_total" in report["summary"], True))
    cases.append(_case("analyze_dimensions",
                       report["dimensions"] == list(SCAN_DIMENSIONS), True))
    cases.append(_case("analyze_separation_clean",
                       len(report["separation"]["hits"]), 0))
    cases.append(_case("analyze_numbering_continuous",
                       report["numbering"]["continuous"], True))
    cases.append(_case("analyze_matched_count",
                       report["summary"]["matched_count"], 1))
    cases.append(_case("render_provenance_rows",
                       len(render_number_provenance_rows(report)),
                       report["summary"]["number_statement_count"]))
    cases.append(_case("render_negative_rows",
                       len(render_negative_rows(report)), 1))
    cases.append(_case("render_scan_report_has_summary",
                       "summary" in render_scan_report(report), True))
    cases.append(_case("render_fingerprint_keys",
                       "main_artifact_sha256" in render_version_fingerprint(
                           "V1", "fp", "sha", []), True))
    cases.append(_case("render_self_test_payload",
                       render_self_test_payload(
                           [{"name": "x", "passed": True}])["passed"], 1))
    md = render_markdown(report, [Check("sample", True, "d", "e")])
    cases.append(_case("render_markdown_has_heading",
                       "结果章节稿" in md, True))
    cases.append(_case("render_markdown_has_section_number",
                       "3.1" in md, True))
    cases.append(_case("render_markdown_idempotent",
                       render_markdown(report, []) == render_markdown(report, []),
                       True))
    cases.append(_case("markdown_table_render",
                       io.markdown_table(["a", "b"], [[1, 2]]).startswith("|"),
                       True))
    return cases


# ---------------------------------------------------------------------------
# 8. 步骤实现
# ---------------------------------------------------------------------------


class Step067(Step):
    """067 results_chapter：结果章节结构校验、数字溯源复算与阴性覆盖比对。"""

    SPEC_NUM = 67  # 与 steps_data.py 的 num=67 对应（审计按字面量校验）
    requires_human = False
    description = ("校验结果与讨论分离、逐条数字溯源复算、阴性结果完整呈现，"
                   "产出结果章节稿与多格式核验记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.config: dict[str, Any] = {}
        self.dataset: ChapterInput | None = None
        self.report: dict[str, Any] = {}
        self.cite_re: re.Pattern[str] = CITE_RE
        self.input_fingerprint = ""
        self.upstream_info: dict[str, Any] = {}
        self.selftest_results: list[dict[str, Any]] = []
        self.written_paths: list[Path] = []

    def _load(self) -> None:
        raw = _require_object(
            self.ctx.require_input(INPUT_NAME, kind="json"), INPUT_NAME)
        self.config = effective_config(self.ctx, raw)
        self.input_fingerprint = sha256_canonical(raw)
        self.cite_re = build_cite_re(self.config["cite_gap_max_chars"])
        self.dataset = load_chapter_input(self.ctx, self.config)
        self.upstream_info = probe_upstream(self.ctx, UPSTREAM_PROBE_NUM)

    def _analyze(self) -> None:
        if self.dataset is None:
            raise AnalysisInvariantError("章节数据未装载，无法分析")
        self.report = analyze_chapter(
            self.dataset, self.config, self.cite_re, self.input_fingerprint)

    def _write(self) -> list[Path]:
        store = self.store
        self.selftest_results = self_test()
        written: list[Path] = []
        report = self.report

        written.append(store.write_json(
            ARTIFACT_CHAPTER_JSON, render_chapter_payload(report)))
        written.append(store.write_json(
            ARTIFACT_PROVENANCE_JSON, render_provenance_payload(report)))
        prov_rows = render_number_provenance_rows(report)
        written.append(store.write_csv(
            ARTIFACT_PROVENANCE_CSV, prov_rows,
            fieldnames=list(PROVENANCE_FIELDS)))
        written.append(store.write_json(
            ARTIFACT_NEGATIVE_JSON, render_negative_payload(report)))
        written.append(store.write_json(
            ARTIFACT_SCAN_REPORT, render_scan_report(report)))
        written.append(store.write_json(
            ARTIFACT_SELFTEST, render_self_test_payload(self.selftest_results)))

        # 主产物内嵌验收断言表，存在自引用；两遍渲染使表内状态与最终一致。
        preview_checks = self._checks(report_text="")
        preview_md = render_markdown(report, preview_checks)
        written.append(store.write_text(ARTIFACT_MD, preview_md))
        final_checks = self._checks(report_text=preview_md)
        final_md = render_markdown(report, final_checks)
        store.write_text(ARTIFACT_MD, final_md)

        main_sha = io.sha256_bytes(final_md.encode(io.ENCODING))
        structured = [
            {"name": p.name, "sha256": io.sha256_file(p)}
            for p in written
            if p.name != ARTIFACT_MD and p.is_file()
        ]
        fingerprint = render_version_fingerprint(
            report["version_tag"], self.input_fingerprint, main_sha, structured)
        written.append(store.write_json(ARTIFACT_FINGERPRINT, fingerprint))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(
                report, final_checks, fingerprint, self.ctx.data_origins)))
        self.written_paths = written
        self.final_checks = final_checks
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        self._analyze()
        written = self._write()
        summary = self.report["summary"]
        return self.ctx.result(
            artifacts=written,
            metrics={
                "section_count": summary["section_count"],
                "result_section_count": summary["result_section_count"],
                "discussion_section_count": summary["discussion_section_count"],
                "number_statement_count": summary["number_statement_count"],
                "matched_count": summary["matched_count"],
                "dangling_key_count": summary["dangling_key_count"],
                "mismatch_count": summary["mismatch_count"],
                "bare_number_count": summary["bare_number_count"],
                "negative_registered": summary["negative_registered"],
                "negative_missing": summary["negative_missing"],
                "uncited_table_number_count": summary["uncited_table_number_count"],
                "issue_total": summary["issue_total"],
                "self_test_passed": sum(1 for c in self.selftest_results
                                        if c["passed"]),
                "self_test_total": len(self.selftest_results),
                "upstream_058_available": self.upstream_info["available"],
                "upstream_058_file_count": self.upstream_info["file_count"],
                "input_fingerprint": self.input_fingerprint,
                "version_tag": self.report["version_tag"],
                "data_origin": self.report["data_origin"],
            },
            note=("章节正文、结果文件登记、阴性清单、假设编号与术语表均来自输入；"
                  "程序只做结构校验、数字溯源复算与集合比对，不代写研究结论"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 067 验收标准逐条转成基于产物内容 / 真实复算的复核断言。"""
        report = self.report
        checks: list[Check] = []
        if not report:
            return [Check("report_analyzed", False, "扫描报告未生成")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        summary = report["summary"]
        separation = report["separation"]
        coverage = report["negative_coverage"]
        tables = report["table_consistency"]
        hyp = report["hypothesis_mapping"]

        checks.append(Check(
            "results_discussion_separation",
            not separation["hits"],
            f"结果段讨论/推测性表述命中 {len(separation['hits'])} 处",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "both_section_kinds_present",
            separation["result_section_count"] >= MIN_RESULT_SECTIONS
            and separation["discussion_section_count"] >= MIN_DISCUSSION_SECTIONS,
            f"结果段 {separation['result_section_count']} 个、"
            f"讨论段 {separation['discussion_section_count']} 个",
            ARTIFACT_CHAPTER_JSON))
        checks.append(Check(
            "every_number_has_source_key",
            summary["bare_number_count"] == 0,
            f"无来源引用键的裸数字 {summary['bare_number_count']} 处",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "every_source_key_resolves",
            summary["dangling_key_count"] == 0,
            f"悬空来源引用键 {summary['dangling_key_count']} 条",
            ARTIFACT_PROVENANCE_JSON))
        checks.append(Check(
            "every_number_recomputes_from_file",
            summary["mismatch_count"] == 0
            and summary["matched_count"] == summary["number_statement_count"],
            f"复算匹配 {summary['matched_count']}/"
            f"{summary['number_statement_count']}，不符 {summary['mismatch_count']} 条",
            ARTIFACT_PROVENANCE_JSON))
        checks.append(Check(
            "provenance_csv_row_count_matches",
            len(io.read_csv(self.store.resolve(ARTIFACT_PROVENANCE_CSV)))
            == summary["number_statement_count"]
            if self.store.exists(ARTIFACT_PROVENANCE_CSV) else False,
            f"CSV 行数应等于数值陈述数 {summary['number_statement_count']}",
            ARTIFACT_PROVENANCE_CSV))
        checks.append(Check(
            "all_negative_results_present",
            not coverage["missing"] and coverage["fully_covered"],
            f"登记 {coverage['registered_count']} 条，遗漏 "
            f"{len(coverage['missing'])} 条：{coverage['missing']}",
            ARTIFACT_NEGATIVE_JSON))
        checks.append(Check(
            "no_positive_only_bias",
            not coverage["positive_only_bias"]
            and coverage["tag_occurrences"] >= coverage["registered_count"],
            f"阴性正文标记 {coverage['tag_occurrences']} 处，"
            f"登记 {coverage['registered_count']} 条",
            ARTIFACT_NEGATIVE_JSON))
        checks.append(Check(
            "negative_findings_json_complete",
            len(render_negative_rows(report)) == coverage["registered_count"]
            if self.store.exists(ARTIFACT_NEGATIVE_JSON) else False,
            f"阴性清单文件逐条留痕 {coverage['registered_count']} 条",
            ARTIFACT_NEGATIVE_JSON))
        checks.append(Check(
            "table_numbers_match_narrative",
            tables["consistent"],
            f"表格未在正文覆盖的数字 {tables['uncited_table_numbers']}",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "hypothesis_ids_all_mapped",
            hyp["fully_mapped"],
            f"假设遗漏 {hyp['comparison']['missing']}、"
            f"悬空 {hyp['comparison']['dangling']}",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "section_numbering_continuous",
            report["numbering"]["continuous"],
            f"编号 {report['numbering']['numbers']}，断点 "
            f"{len(report['numbering']['issues'])} 处",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "terminology_consistent",
            report["terminology_check"]["consistent"],
            f"术语违规 {summary['terminology_issue_count']} 处",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "version_fingerprint_recorded",
            bool(report_text) and bool(self.input_fingerprint)
            and self.input_fingerprint in report_text
            and report["version_tag"] in report_text,
            f"主产物声明输入指纹 {self.input_fingerprint[:12]}… 与版本标签",
            ARTIFACT_MD))
        sections = report["sections"]
        checks.append(Check(
            "markdown_contains_all_sections",
            bool(report_text) and all(
                s["number"] in report_text and s["heading"] in report_text
                for s in sections),
            f"主产物含全部 {len(sections)} 个小节编号与标题",
            ARTIFACT_MD))
        scan = render_scan_report(report)
        dimension_fields = (
            "separation", "bare_numbers", "mismatch_rows",
            "negative_coverage", "table_consistency", "hypothesis_mapping",
            "numbering", "terminology_check",
        )
        checks.append(Check(
            "scan_report_aggregates_all_dimensions",
            scan.get("dimensions") == list(SCAN_DIMENSIONS)
            and "summary" in scan and "issues" in scan
            and all(field in scan for field in dimension_fields),
            f"扫描报告覆盖 {len(SCAN_DIMENSIONS)} 个维度及 "
            f"{len(dimension_fields)} 个聚合字段",
            ARTIFACT_SCAN_REPORT))
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.selftest_results)
            and all(c["passed"] for c in self.selftest_results),
            f"内嵌自测 {sum(1 for c in self.selftest_results if c['passed'])}"
            f"/{len(self.selftest_results)} 通过",
            ARTIFACT_SELFTEST))
        dataset = self.dataset
        checks.append(Check(
            "structured_chapter_json_roundtrip",
            dataset is not None
            and ChapterInput.from_dict(dataset.to_dict()).to_dict()
            == dataset.to_dict(),
            "章节结构 JSON 往返一致", ARTIFACT_CHAPTER_JSON))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        """最终验收：结构断言 + 版本指纹文件与磁盘产物字节级一致性。"""
        checks = list(self._checks())
        try:
            fingerprint = self.store.read_json(ARTIFACT_FINGERPRINT)
            main_path = self.store.resolve(ARTIFACT_MD)
            main_ok = (fingerprint.get("main_artifact_sha256")
                       == io.sha256_file(main_path))
            structured = fingerprint.get("structured_artifacts", [])
            struct_ok = bool(structured) and all(
                io.sha256_file(self.store.resolve(str(item["name"])))
                == item["sha256"]
                for item in structured
            )
            input_ok = (fingerprint.get("input_fingerprint")
                        == self.input_fingerprint)
            checks.append(Check(
                "fingerprint_file_integrity",
                bool(main_ok and struct_ok and input_ok),
                f"主产物指纹 {'一致' if main_ok else '不一致'}，"
                f"结构化产物 {len(structured)} 个"
                f"{'一致' if struct_ok else '不一致'}",
                ARTIFACT_FINGERPRINT))
        except (FileNotFoundError, ValueError, KeyError, OSError) as exc:
            checks.append(Check(
                "fingerprint_file_integrity", False,
                f"版本指纹文件读取/复核失败：{exc}", ARTIFACT_FINGERPRINT))
        return checks


STEP_CLASS = Step067


# ---------------------------------------------------------------------------
# 9. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 067 results_chapter：结果讨论分离、数字溯源复算、阴性覆盖比对")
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
        outcome = STEP_CLASS(ctx).execute()
        print(json.dumps(outcome.as_dict(), ensure_ascii=False, indent=2))
        return 0 if outcome.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
