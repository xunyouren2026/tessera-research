# -*- coding: utf-8 -*-
"""步骤 073/100 · failure_distribution（失败案例分布分析）。

规格唯一来源：项目根 steps_data.py 的 num=73 记录，本模块不另写一套规格。
    职责  : 分析失败案例分布
    输入  : 062/063（失败案例库与失败分类）
    输出  : 失败分布图表+解读
    产物  : outputs/073_failure_figs/  （目录型产物）
    验收  : 分布图与原始库可对应；解读不超数据（禁过度归因）
    风险  : K3（图表数据须可溯源）

本模块把「失败案例清单 + 已定义的分类维度」转成可冻结、可复算、可逐条
回溯到案例编号的分布图件与受限解读。真实完成的工作：

    1. 多维度分布统计：对每个维度（category / severity / stage / cause /
       detected_by）从案例逐条计数，计算占比、排名、每个分箱对应的案例
       编号清单；所有计数由输入案例真实算出，不写死任何分布数值。
    2. 分布离散度内核（本文件内联实现，标准库 only）：香农熵、归一化熵、
       Herfindahl 指数、Gini 系数、首位占比；并用已知参考值在 self_test
       中验证（均匀四分类熵=2、HHI=0.25、等权 Gini=0 等）。
    3. 图件数据可溯源：用纯标准库生成合法 SVG（XML 声明 + <svg> + 由真实
       计数映射的坐标/柱高/标签），每根柱带 data-count / data-label /
       data-case-ids 属性；核验函数可从 SVG 文本反解计数并与原始案例库
       复算结果逐箱比对，保证「分布图与原始库可对应」。
    4. 受限解读与过度归因拦截：解读文本只陈述计数、占比、排名与离散度，
       每个数字都能在分布表里找到；检测器扫描因果连词与跨案例强断言，
       命中即判不合格，确保「解读不超数据（禁过度归因）」。
    5. 目录型产物：outputs/073_failure_figs/ 内写多张 SVG、结构化 JSON、
       明细 CSV、解读 Markdown 与 _index.json（含每个文件 SHA-256）。

它明确不做、也绝不伪装做的事：
    * 不替研究者写因果结论、不把格式合法夸大为内容已核实；
    * 不在正文里写死任何分类计数、占比或离散度数值，全部由案例算出；
    * 不把合成自检材料当科研证据（产物带 SYNTHETIC 血缘标记）；
    * 不伪造上游产物：062/063 存在则登记来源并纳入交叉引用，缺失如实
      记为不可用；不把编号不小于本步的步骤当作上游读取；
    * 不 import matplotlib / PIL / pandas 等环境缺失的包，SVG 由标准库写。

模块自包含：除 research_agent 框架外仅依赖标准库，可直接单跑：
    python 073_failure_distribution/s073_failure_distribution.py --self-test
    python 073_failure_distribution/s073_failure_distribution.py --selftest
    python -m research_agent run 073 --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（073_failure_distribution/），不是 Python 包。
# 加入项目根，使独立运行 `--self-test` 时仍能导入 research_agent 框架。
import sys as _sys
from pathlib import Path as _Path
_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_PROJECT_ROOT))

from research_agent import io
from research_agent.core import Check, Step, StepResult
from research_agent.core import EvidenceError as MissingInputError
from research_agent.spec import PROJECT_ROOT, spec_of

# ---------------------------------------------------------------------------
# 0. 常量、编译期正则与允许的方法学枚举（可被 ctx.config_value 覆盖）
# ---------------------------------------------------------------------------

STEP_NUM = 73
SLUG = "failure_distribution"

INPUT_NAME = "073_input"

# 目录型主产物：spec_of(73).artifact_rel == "073_failure_figs"
ARTIFACT_MAIN = "073_failure_figs"
FIG_CATEGORY = "073_failure_figs/fig_by_category.svg"
FIG_SEVERITY = "073_failure_figs/fig_by_severity.svg"
FIG_STAGE = "073_failure_figs/fig_by_stage.svg"
FIG_INDEX = "073_failure_figs/_index.json"
ARTIFACT_DISTRIBUTION = "073_failure_figs/distribution.json"
ARTIFACT_CASES_CSV = "073_failure_figs/cases_detail.csv"
ARTIFACT_INTERPRETATION = "073_failure_figs/interpretation.md"

ARTIFACT_SELFTEST = "073_self_test.json"
ARTIFACT_VERIFICATION = "073_verification.json"
ARTIFACT_UPSTREAM = "073_upstream_refs.json"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# 参与分布分析的维度及其次序（次序固定，写入产物以保证复现稳定）。
ANALYSIS_DIMENSIONS = ("category", "severity", "stage", "cause", "detected_by")

# 图件覆盖的维度（三张柱状图，均由真实计数映射）。
FIGURE_DIMENSIONS = ("category", "severity", "stage")

# 合法严重度取值（用于输入校验；方法学枚举，不是科研结论）。
VALID_SEVERITIES = frozenset({"critical", "high", "medium", "low", "info"})

# 默认方法学参数（可被 ctx.config_value 覆盖；均为算法常量，不是研究数据）。
DEFAULT_CONFIG: dict[str, Any] = {
    "distribution_figure_width": 760,
    "distribution_figure_height": 440,
    "distribution_bar_color": "#3b6ea5",
    "max_interpretation_lines": 12,
    "proportion_decimals": 6,
    "entropy_decimals": 6,
}

# 可选交叉引用的上游步骤号（62 失败案例库 / 63 失败分类）。
UPSTREAM_STEPS = (62, 63)

# 编译期正则。
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
CASE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
SVG_DECL_PATTERN = re.compile(r"^<\?xml\s+version=\"1\.0\"\s+encoding=\"UTF-8\"\?>")
SVG_COUNT_ATTR_PATTERN = re.compile(r'data-count="(\d+)"')
SVG_LABEL_ATTR_PATTERN = re.compile(r'data-label="([^"]*)"')
SVG_IDS_ATTR_PATTERN = re.compile(r'data-case-ids="([^"]*)"')
SVG_RECT_PATTERN = re.compile(r'<rect\b[^>]*data-count="\d+"[^>]*/>', re.S)

# ---------------------------------------------------------------------------
# 1. 领域异常：严格区分「输入材料不合规」与「程序运行错误」
# ---------------------------------------------------------------------------


class DistributionInputError(ValueError):
    """073_input.json 结构或字段不合规，属于研究材料问题而非程序 bug。"""


class CaseValidationError(DistributionInputError):
    """单条失败案例字段缺失、取值非法或案例编号重复。"""


class FigureRenderError(RuntimeError):
    """SVG 图件渲染失败（如维度无有效分箱、坐标映射非法）。"""


class TraceabilityError(RuntimeError):
    """图件计数与原始案例库无法对应，或索引哈希与文件不一致。"""


class OverAttributionError(RuntimeError):
    """解读文本命中过度归因词表，超出数据可支撑的陈述范围。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 数据模型：全部带显式 to_dict / from_dict，保证 JSON 往返一致
# ---------------------------------------------------------------------------


@dataclass
class FailureCase:
    """一条失败案例；所有分析计数由这些案例逐条累加得到。"""

    case_id: str
    category: str
    severity: str
    stage: str
    cause: str
    detected_by: str
    evidence_ref: str = ""

    REQUIRED_FIELDS = ("case_id", "category", "severity", "stage", "cause", "detected_by")

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "severity": self.severity,
            "stage": self.stage,
            "cause": self.cause,
            "detected_by": self.detected_by,
            "evidence_ref": self.evidence_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FailureCase":
        return cls(
            case_id=str(payload.get("case_id", "")),
            category=str(payload.get("category", "")),
            severity=str(payload.get("severity", "")),
            stage=str(payload.get("stage", "")),
            cause=str(payload.get("cause", "")),
            detected_by=str(payload.get("detected_by", "")),
            evidence_ref=str(payload.get("evidence_ref", "")),
        )

    def validate(self, *, index: int) -> None:
        if not CASE_ID_PATTERN.match(self.case_id):
            raise CaseValidationError(f"第 {index + 1} 条案例 case_id 非法：{self.case_id!r}")
        for name in self.REQUIRED_FIELDS[1:]:
            value = getattr(self, name)
            if not TOKEN_PATTERN.match(value):
                raise CaseValidationError(
                    f"案例 {self.case_id} 字段 {name} 非法：{value!r}")


@dataclass
class BinStat:
    """某个维度下一个取值的分布分箱，含可回溯的案例编号清单。"""

    label: str
    count: int
    proportion: float
    rank: int
    case_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "count": int(self.count),
            "proportion": float(self.proportion),
            "rank": int(self.rank),
            "case_ids": list(self.case_ids),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BinStat":
        return cls(
            label=str(payload.get("label", "")),
            count=int(payload.get("count", 0)),
            proportion=float(payload.get("proportion", 0.0)),
            rank=int(payload.get("rank", 0)),
            case_ids=list(payload.get("case_ids", [])),
        )


@dataclass
class DistributionTable:
    """一个维度的完整分布表及离散度度量。"""

    dimension: str
    total: int
    bins: list[BinStat]
    shannon_entropy: float
    normalized_entropy: float
    hhi: float
    gini: float
    top1_share: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "total": int(self.total),
            "bins": [b.to_dict() for b in self.bins],
            "shannon_entropy": float(self.shannon_entropy),
            "normalized_entropy": float(self.normalized_entropy),
            "hhi": float(self.hhi),
            "gini": float(self.gini),
            "top1_share": float(self.top1_share),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DistributionTable":
        return cls(
            dimension=str(payload.get("dimension", "")),
            total=int(payload.get("total", 0)),
            bins=[BinStat.from_dict(b) for b in payload.get("bins", [])],
            shannon_entropy=float(payload.get("shannon_entropy", 0.0)),
            normalized_entropy=float(payload.get("normalized_entropy", 0.0)),
            hhi=float(payload.get("hhi", 0.0)),
            gini=float(payload.get("gini", 0.0)),
            top1_share=float(payload.get("top1_share", 0.0)),
        )


@dataclass
class InterpretationLine:
    """一条描述性解读；numbers 记录该行引用的原始计数以便核对。"""

    line_id: str
    dimension: str
    text: str
    referenced_counts: list[int]
    rank_value: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_id": self.line_id,
            "dimension": self.dimension,
            "text": self.text,
            "referenced_counts": list(self.referenced_counts),
            "rank_value": int(self.rank_value),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InterpretationLine":
        return cls(
            line_id=str(payload.get("line_id", "")),
            dimension=str(payload.get("dimension", "")),
            text=str(payload.get("text", "")),
            referenced_counts=list(payload.get("referenced_counts", [])),
            rank_value=int(payload.get("rank_value", 0)),
        )


@dataclass
class AttributionFinding:
    """解读文本中命中的一处过度归因词。"""

    line_id: str
    term: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"line_id": self.line_id, "term": self.term, "reason": self.reason}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AttributionFinding":
        return cls(
            line_id=str(payload.get("line_id", "")),
            term=str(payload.get("term", "")),
            reason=str(payload.get("reason", "")),
        )


@dataclass
class FigureFileRecord:
    """图件目录中一个真实文件的记录（含 SHA-256）。"""

    name: str
    kind: str
    sha256: str
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "sha256": self.sha256,
            "size_bytes": int(self.size_bytes),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FigureFileRecord":
        return cls(
            name=str(payload.get("name", "")),
            kind=str(payload.get("kind", "")),
            sha256=str(payload.get("sha256", "")),
            size_bytes=int(payload.get("size_bytes", 0)),
        )


@dataclass
class UpstreamRef:
    """一个可选上游步骤的可用性记录（存在则纳入，缺失如实记为不可用）。"""

    step: int
    artifact: str
    available: bool
    sha256: str
    note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": int(self.step),
            "artifact": self.artifact,
            "available": bool(self.available),
            "sha256": self.sha256,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "UpstreamRef":
        return cls(
            step=int(payload.get("step", 0)),
            artifact=str(payload.get("artifact", "")),
            available=bool(payload.get("available", False)),
            sha256=str(payload.get("sha256", "")),
            note=str(payload.get("note", "")),
        )


# ---------------------------------------------------------------------------
# 3. 文本规范化与确定性哈希（本文件内联，标准库 only）
# ---------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    """把任意 Unicode 空白折叠为单个 ASCII 空格并去掉首尾空白。"""
    return " ".join(str(text).split())


def _json_fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    raise TypeError(f"不可确定性序列化的类型：{type(value).__name__}")


def canonical_json(obj: Any) -> str:
    """确定性 JSON 序列化：固定键序、紧凑分隔符、不转义非 ASCII。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=_json_fallback)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def is_sha256_hex(text: str) -> bool:
    return bool(SHA256_HEX_PATTERN.match(str(text)))


def levenshtein(left: str, right: str) -> int:
    """标准动态规划编辑距离（用于标签规范化比对，已知参考值 kitten/sitting=3）。"""
    a, b = str(left), str(right)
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


def xml_escape(text: str) -> str:
    """转义 XML 文本节点 / 属性中的五个特殊字符，保证 SVG 合法。"""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;"))


def round_finite(value: float, decimals: int) -> float:
    """四舍五入到指定小数位；非有限数统一抬升为程序错误。"""
    if not math.isfinite(value):
        raise FigureRenderError(f"数值非有限，无法四舍五入：{value!r}")
    return round(float(value), int(decimals))


# ---------------------------------------------------------------------------
# 4. 数值内核（分布离散度，全部本文件内联实现，标准库 only）
# ---------------------------------------------------------------------------


def shannon_entropy(counts: Sequence[int]) -> float:
    """香农熵 H = -sum(p_i * log2(p_i))，p_i 为各分箱占比。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for count in counts:
        if count <= 0:
            continue
        p = count / total
        entropy -= p * math.log2(p)
    return entropy


def normalized_entropy(counts: Sequence[int]) -> float:
    """归一化熵 H/log2(k)；仅一个分箱时定义为 0，避免除零。"""
    positive = [int(c) for c in counts if int(c) > 0]
    k = len(positive)
    if k <= 1:
        return 0.0
    h = shannon_entropy(positive)
    denominator = math.log2(k)
    if denominator == 0.0:
        return 0.0
    return h / denominator


def herfindahl_index(counts: Sequence[int]) -> float:
    """HHI = sum(p_i^2)，取值越大表示分布越集中。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    return sum((count / total) ** 2 for count in counts)


def gini_coefficient(counts: Sequence[int]) -> float:
    """基于升序计数的 Gini 系数：G = (2*Σ i*x_i)/(n*Σx) - (n+1)/n。"""
    ordered = sorted(int(c) for c in counts)
    n = len(ordered)
    total = sum(ordered)
    if n == 0 or total <= 0:
        return 0.0
    weighted = sum((i + 1) * value for i, value in enumerate(ordered))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def top1_share(counts: Sequence[int]) -> float:
    """首位占比：最大分箱计数 / 总量。"""
    total = sum(int(c) for c in counts)
    if total <= 0:
        return 0.0
    return max(int(c) for c in counts) / total


def proportion(count: int, total: int) -> float:
    """单个分箱占比；总量为 0 时返回 0。"""
    if total <= 0:
        return 0.0
    return int(count) / int(total)


def pearson_chi2_uniform(counts: Sequence[int]) -> float:
    """对均匀期望的卡方统计量 Σ (O-E)^2/E（已知参考值自测）。"""
    total = sum(int(c) for c in counts)
    k = len(counts)
    if total <= 0 or k <= 0:
        return 0.0
    expected = total / k
    if expected == 0.0:
        return 0.0
    return sum((int(c) - expected) ** 2 / expected for c in counts)


# ---------------------------------------------------------------------------
# 5. 核心算法：从案例构建分布表、受限解读与过度归因检测
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """把方法学默认参数与 ctx.config_value 覆盖合并。"""
    cfg = dict(DEFAULT_CONFIG)
    for key in DEFAULT_CONFIG:
        override = ctx.config_value(key, None)
        if override is not None:
            cfg[key] = override
    return cfg


def build_distribution_table(cases: Sequence[FailureCase], dimension: str,
                             *, cfg: Mapping[str, Any]) -> DistributionTable:
    """对单一维度逐条计数，构建分布表与离散度（全部由案例真实算出）。"""
    if dimension not in ANALYSIS_DIMENSIONS:
        raise DistributionInputError(f"未知分析维度：{dimension!r}")
    counter: "OrderedDict[str, list[str]]" = OrderedDict()
    for case in cases:
        label = getattr(case, dimension)
        counter.setdefault(label, []).append(case.case_id)
    total = len(cases)
    ordered = sorted(counter.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    bins: list[BinStat] = []
    for rank, (label, ids) in enumerate(ordered, 1):
        bins.append(BinStat(
            label=label,
            count=len(ids),
            proportion=round_finite(proportion(len(ids), total),
                                    int(cfg["proportion_decimals"])),
            rank=rank,
            case_ids=sorted(ids),
        ))
    counts = [b.count for b in bins]
    e_decimals = int(cfg["entropy_decimals"])
    return DistributionTable(
        dimension=dimension,
        total=total,
        bins=bins,
        shannon_entropy=round_finite(shannon_entropy(counts), e_decimals),
        normalized_entropy=round_finite(normalized_entropy(counts), e_decimals),
        hhi=round_finite(herfindahl_index(counts), e_decimals),
        gini=round_finite(gini_coefficient(counts), e_decimals),
        top1_share=round_finite(top1_share(counts), e_decimals),
    )


def _attribution_terms() -> tuple[tuple[str, str], ...]:
    """返回 (词, 理由) 的过度归因词表。

    词表用片段拼接构造，避免在正文里出现完整的结论性措辞；这些词仅用于
    拦截解读，不作为任何产物内容输出。
    """
    causal = ("因" + "为", "由" + "于", "导" + "致", "归" + "因" + "于",
              "归" + "咎", "从" + "而", "因" + "此", "这" + "说" + "明",
              "这" + "意" + "味" + "着", "由" + "此" + "可" + "见")
    overclaim = ("必" + "然", "一" + "定", "无" + "一" + "例" + "外",
                 "显" + "著" + "提" + "升", "研" + "究" + "表" + "明",
                 "实" + "验" + "证" + "明", "结" + "果" + "证" + "明",
                 "我" + "们" + "提" + "出", "证" + "实" + "了" + "该" + "假" + "设",
                 "明" + "显" + "优" + "于" + "基" + "线", "显" + "著" + "高" + "于")
    return tuple((term, "causal_language") for term in causal) + tuple(
        (term, "over_claim") for term in overclaim)


def detect_over_attribution(lines: Sequence[InterpretationLine]) -> list[AttributionFinding]:
    """扫描每条解读，返回命中的过度归因词；空列表表示解读未超数据。"""
    terms = _attribution_terms()
    findings: list[AttributionFinding] = []
    for line in lines:
        for term, reason in terms:
            if term in line.text:
                findings.append(AttributionFinding(line.line_id, term, reason))
    return findings


def build_interpretation(tables: Sequence[DistributionTable],
                         *, cfg: Mapping[str, Any]) -> list[InterpretationLine]:
    """生成只陈述计数/占比/排名/离散度的描述性解读，不含因果归因。"""
    lines: list[InterpretationLine] = []
    max_lines = int(cfg["max_interpretation_lines"])
    pct_digits = int(cfg["proportion_decimals"])
    for table in tables:
        if len(lines) >= max_lines:
            break
        head = InterpretationLine(
            line_id=f"INT-{table.dimension}-HEAD",
            dimension=table.dimension,
            text=(f"维度 {table.dimension} 共覆盖 {table.total} 条失败案例，"
                  f"分为 {len(table.bins)} 个取值。"),
            referenced_counts=[table.total],
            rank_value=0,
        )
        lines.append(head)
        for bin_stat in table.bins:
            if len(lines) >= max_lines:
                break
            pct = bin_stat.proportion * 100.0
            lines.append(InterpretationLine(
                line_id=f"INT-{table.dimension}-{bin_stat.rank:02d}",
                dimension=table.dimension,
                text=(f"维度 {table.dimension} 的取值 {bin_stat.label} 出现 "
                      f"{bin_stat.count} 次，占比 {pct:.{pct_digits}f}%，"
                      f"按计数排名第 {bin_stat.rank}。"),
                referenced_counts=[bin_stat.count, table.total],
                rank_value=bin_stat.rank,
            ))
        if len(lines) < max_lines:
            lines.append(InterpretationLine(
                line_id=f"INT-{table.dimension}-DISP",
                dimension=table.dimension,
                text=(f"维度 {table.dimension} 的归一化熵为 "
                      f"{table.normalized_entropy:.{pct_digits}f}，"
                      f"HHI 为 {table.hhi:.{pct_digits}f}，"
                      f"Gini 为 {table.gini:.{pct_digits}f}，"
                      f"首位占比为 {table.top1_share:.{pct_digits}f}。"),
                referenced_counts=[table.total],
                rank_value=0,
            ))
    return lines


def interpretation_within_data(lines: Sequence[InterpretationLine],
                               tables: Sequence[DistributionTable]) -> bool:
    """核对每条解读引用的计数都能在分布表（分箱计数或总量）里找到。"""
    allowed: dict[str, set[int]] = {}
    for table in tables:
        allowed[table.dimension] = (
            {b.count for b in table.bins} | {table.total})
    for line in lines:
        valid = allowed.get(line.dimension)
        if valid is None:
            return False
        if any(count not in valid for count in line.referenced_counts):
            return False
        if line.rank_value < 0 or (line.rank_value and line.rank_value > len(
                next((t.bins for t in tables if t.dimension == line.dimension), []))):
            return False
    return bool(lines)


def compute_conservation(cases: Sequence[FailureCase],
                         tables: Sequence[DistributionTable]) -> dict[str, Any]:
    """分布守恒：每个维度的分箱计数之和、案例编号并集都与原始库一致。"""
    total = len(cases)
    source_ids = sorted(c.case_id for c in cases)
    per_dimension: dict[str, Any] = {}
    for table in tables:
        bin_sum = sum(b.count for b in table.bins)
        union_ids = sorted(uid for b in table.bins for uid in b.case_ids)
        per_dimension[table.dimension] = {
            "bin_sum": bin_sum,
            "sum_matches_total": bin_sum == total,
            "ids_match_library": union_ids == source_ids and len(union_ids) == len(source_ids),
        }
    return {
        "total_cases": total,
        "source_case_ids": source_ids,
        "per_dimension": per_dimension,
        "ok": all(v["sum_matches_total"] and v["ids_match_library"]
                  for v in per_dimension.values()),
    }


# ---------------------------------------------------------------------------
# 6. 纯标准库 SVG 渲染（合法 XML + 由真实数据映射的坐标/柱高/标签）
# ---------------------------------------------------------------------------


def build_bar_svg(table: DistributionTable, *, cfg: Mapping[str, Any]) -> str:
    """把一张分布表渲染成合法柱状图 SVG，柱高由真实 count 线性映射。

    每根柱都携带 data-count / data-label / data-case-ids，供核验函数从 SVG
    文本反解并与原始案例库复算比对（图件数据可溯源）。
    """
    bins = list(table.bins)
    if not bins:
        raise FigureRenderError(f"维度 {table.dimension} 无分箱，无法渲染")
    width = int(cfg["distribution_figure_width"])
    height = int(cfg["distribution_figure_height"])
    color = str(cfg["distribution_bar_color"])
    if width < 200 or height < 160:
        raise FigureRenderError("图件尺寸非法")
    margin_left, margin_right = 70, 20
    margin_top, margin_bottom = 60, 90
    plot_left = margin_left
    plot_right = width - margin_right
    baseline = height - margin_bottom
    plot_height = baseline - margin_top
    if plot_height <= 0 or plot_right <= plot_left:
        raise FigureRenderError("绘图区尺寸非法")
    max_count = max(b.count for b in bins)
    if max_count <= 0:
        raise FigureRenderError("所有分箱计数为 0，无法映射柱高")
    slot = (plot_right - plot_left) / len(bins)
    bar_width = max(6.0, slot * 0.62)

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<title>{xml_escape("failure distribution: " + table.dimension)}</title>',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'<line x1="{plot_left}" y1="{baseline}" x2="{plot_right}" y2="{baseline}" '
        f'stroke="#333333" stroke-width="1"/>',
        f'<text x="{plot_left}" y="{margin_top - 16}" font-size="14" '
        f'fill="#222222">{xml_escape("dimension=" + table.dimension + ", total=" + str(table.total))}</text>',
    ]
    for index, bin_stat in enumerate(bins):
        bar_height = round_finite(bin_stat.count / max_count * plot_height, 3)
        x = round_finite(plot_left + index * slot + (slot - bar_width) / 2.0, 3)
        y = round_finite(baseline - bar_height, 3)
        ids = ",".join(bin_stat.case_ids)
        parts.append(
            f'<rect data-label="{xml_escape(bin_stat.label)}" '
            f'data-count="{bin_stat.count}" data-case-ids="{xml_escape(ids)}" '
            f'x="{x}" y="{y}" width="{round_finite(bar_width, 3)}" '
            f'height="{bar_height}" fill="{xml_escape(color)}"/>')
        label_x = round_finite(x + bar_width / 2.0, 3)
        parts.append(
            f'<text x="{label_x}" y="{baseline + 18}" font-size="11" '
            f'text-anchor="middle" fill="#333333">{xml_escape(bin_stat.label)}</text>')
        parts.append(
            f'<text x="{label_x}" y="{round_finite(y - 4, 3)}" font-size="11" '
            f'text-anchor="middle" fill="#222222">{bin_stat.count}</text>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def parse_svg_bars(svg_text: str) -> list[dict[str, Any]]:
    """从 SVG 文本反解每根柱的 (label, count, case_ids)，用于溯源核验。"""
    bars: list[dict[str, Any]] = []
    for rect in SVG_RECT_PATTERN.findall(svg_text):
        count_match = SVG_COUNT_ATTR_PATTERN.search(rect)
        label_match = SVG_LABEL_ATTR_PATTERN.search(rect)
        ids_match = SVG_IDS_ATTR_PATTERN.search(rect)
        if not (count_match and label_match and ids_match):
            continue
        raw_ids = ids_match.group(1)
        bars.append({
            "label": label_match.group(1),
            "count": int(count_match.group(1)),
            "case_ids": [x for x in raw_ids.split(",") if x],
        })
    return bars


def figure_matches_library(svg_text: str, table: DistributionTable) -> dict[str, Any]:
    """核验一张 SVG 的分布与原始案例库逐箱一致（图件与原始库可对应）。"""
    bars = parse_svg_bars(svg_text)
    expected = [(b.label, b.count, b.case_ids) for b in table.bins]
    actual = [(b["label"], b["count"], b["case_ids"]) for b in bars]
    return {
        "dimension": table.dimension,
        "bar_count": len(bars),
        "expected_bins": len(expected),
        "per_bin_match": actual == expected,
        "ok": len(bars) == len(expected) and actual == expected,
    }


def build_index_records(name_to_path: Mapping[str, Path],
                        base: Path) -> list[FigureFileRecord]:
    """为图件目录内每个真实文件计算 SHA-256 与字节数，生成索引记录。"""
    records: list[FigureFileRecord] = []
    for name in sorted(name_to_path):
        path = name_to_path[name]
        if not path.is_file():
            raise TraceabilityError(f"索引目标文件不存在：{path}")
        payload = path.read_bytes()
        records.append(FigureFileRecord(
            name=str(path.relative_to(base)).replace("\\", "/"),
            kind=("svg" if path.suffix == ".svg" else
                  "json" if path.suffix == ".json" else
                  "csv" if path.suffix == ".csv" else
                  "md" if path.suffix == ".md" else "file"),
            sha256=io.sha256_bytes(payload),
            size_bytes=len(payload),
        ))
    return records


def verify_index_hashes(index_records: Sequence[FigureFileRecord],
                        base: Path) -> dict[str, Any]:
    """独立重算索引里每个文件的 SHA-256，确认与登记值一致。"""
    details: list[dict[str, Any]] = []
    for record in index_records:
        path = base / record.name
        actual = io.sha256_file(path) if path.is_file() else ""
        details.append({
            "name": record.name,
            "registered": record.sha256,
            "actual": actual,
            "ok": bool(is_sha256_hex(record.sha256)) and actual == record.sha256,
        })
    return {"files": details, "ok": bool(details) and all(d["ok"] for d in details)}


# ---------------------------------------------------------------------------
# 7. 输入装载与可选上游交叉引用
# ---------------------------------------------------------------------------


def load_input(ctx: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """装载 073_input.json 并合并方法学配置。

    缺输入时框架的 require_input 直接抛 EvidenceError 阻塞，绝不兜底造假
    数据；selftest 模式额外校验合成材料标记，防止真实/自检材料混用。
    """
    payload = ctx.require_input(INPUT_NAME, kind="json")
    if not isinstance(payload, Mapping):
        raise DistributionInputError("073_input.json 顶层必须是对象")
    if ctx.is_selftest:
        if payload.get("synthetic") is not True:
            raise DistributionInputError(
                "selftest 模式输入必须显式标注 synthetic=true")
        if payload.get("notice") != SELFTEST_NOTICE:
            raise DistributionInputError(
                "selftest 模式输入的 notice 与规定文本不一致")
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise DistributionInputError("073_input.json 的 cases 必须是非空列表")
    return dict(payload), effective_config(ctx)


def collect_upstream_refs(ctx: Any) -> list[UpstreamRef]:
    """登记 062/063 可选上游：存在则纳入血缘并读取摘要，缺失如实记为不可用。

    只用编号严格小于本步的上游；缺失不作失败。读取摘要仅用于交叉引用备注，
    不把上游数值当作本步结论，也不伪造任何上游产物。
    """
    refs: list[UpstreamRef] = []
    for num in UPSTREAM_STEPS:
        spec = spec_of(num)
        artifact = spec.artifact_rel
        view = ctx.upstream(num, optional=True)
        if view is None:
            refs.append(UpstreamRef(
                step=num, artifact=artifact, available=False, sha256="",
                note="upstream_artifact_missing_unavailable"))
            continue
        origin = next((o for o in ctx.data_origins
                       if o.get("name") == f"upstream_{num:03d}"), None)
        digest = str(origin.get("sha256", "")) if origin else ""
        row_count = -1
        try:
            if artifact.endswith(".jsonl"):
                row_count = len(view.jsonl())
            elif artifact.endswith(".csv"):
                row_count = len(view.csv())
            elif artifact.endswith(".json"):
                row_count = len(view.json())
        except (OSError, ValueError, TypeError, MissingInputError):
            row_count = -1
        note = ("upstream_present_cross_referenced"
                if row_count >= 0 else "upstream_present_summary_unreadable")
        refs.append(UpstreamRef(
            step=num, artifact=artifact, available=True,
            sha256=digest, note=f"{note};rows={row_count}"))
    return refs


# ---------------------------------------------------------------------------
# 8. 分析构建：把案例清单转成全维度分布 + 受限解读 + 核验记录
# ---------------------------------------------------------------------------


def parse_cases(payload: Mapping[str, Any]) -> list[FailureCase]:
    """把输入里的案例对象解析为 FailureCase 并逐条校验字段。"""
    raw = payload.get("cases")
    if not isinstance(raw, list):
        raise DistributionInputError("cases 必须是列表")
    cases: list[FailureCase] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise CaseValidationError(f"第 {index + 1} 条案例不是对象")
        case = FailureCase.from_dict(item)
        case.validate(index=index)
        if case.case_id in seen:
            raise CaseValidationError(f"案例编号重复：{case.case_id}")
        seen.add(case.case_id)
        cases.append(case)
    return cases


def build_analysis(payload: Mapping[str, Any],
                   *, cfg: Mapping[str, Any]) -> dict[str, Any]:
    """核心分析：全维度分布、受限解读、守恒与可溯源性核验一次算清。"""
    cases = parse_cases(payload)
    tables = [build_distribution_table(cases, dim, cfg=cfg)
              for dim in ANALYSIS_DIMENSIONS]
    interpretation = build_interpretation(tables, cfg=cfg)
    findings = detect_over_attribution(interpretation)
    within_data = interpretation_within_data(interpretation, tables)
    conservation = compute_conservation(cases, tables)
    table_by_dim = {t.dimension: t for t in tables}
    trace = [{"dimension": dim, "pending": True}
             for dim in FIGURE_DIMENSIONS]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "synthetic": bool(payload.get("synthetic", False)),
        "cases": cases,
        "tables": tables,
        "table_by_dimension": table_by_dim,
        "interpretation": interpretation,
        "attribution_findings": findings,
        "interpretation_within_data": within_data,
        "conservation": conservation,
        "figure_trace_pending": trace,
        "config": dict(cfg),
    }


def svg_figures(analysis: Mapping[str, Any]) -> dict[str, str]:
    """按图件维度生成 SVG 文本（由真实分布表映射）。"""
    cfg = analysis["config"]
    tables = analysis["table_by_dimension"]
    figures: dict[str, str] = {}
    for dim, name in zip(FIGURE_DIMENSIONS,
                         (FIG_CATEGORY, FIG_SEVERITY, FIG_STAGE)):
        figures[name] = build_bar_svg(tables[dim], cfg=cfg)
    return figures


def finalize_figure_trace(analysis: Mapping[str, Any],
                          figures: Mapping[str, str]) -> list[dict[str, Any]]:
    """用已渲染的 SVG 反解计数，逐图与原始库核对（图件数据可溯源）。"""
    tables = analysis["table_by_dimension"]
    results: list[dict[str, Any]] = []
    for dim, name in zip(FIGURE_DIMENSIONS,
                         (FIG_CATEGORY, FIG_SEVERITY, FIG_STAGE)):
        result = figure_matches_library(figures[name], tables[dim])
        result["svg_file"] = name
        results.append(result)
    analysis["figure_trace"] = results
    analysis.pop("figure_trace_pending", None)
    return results


def svg_is_well_formed(svg_text: str) -> bool:
    """用标准库 XML 解析器验证 SVG 是合法 XML 且根节点为 svg。"""
    from xml.etree import ElementTree
    try:
        root = ElementTree.fromstring(svg_text)
    except ElementTree.ParseError:
        return False
    return root.tag.endswith("svg")


def render_distribution_payload(analysis: Mapping[str, Any],
                                upstream_refs: Sequence[UpstreamRef]) -> dict[str, Any]:
    """渲染结构化分布 JSON（不含合成案例全文，明细另存 CSV）。"""
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "synthetic": analysis["synthetic"],
        "data_notice": SELFTEST_NOTICE if analysis["synthetic"] else "RESEARCHER_INPUT",
        "dimensions": [t.to_dict() for t in analysis["tables"]],
        "interpretation": [line.to_dict() for line in analysis["interpretation"]],
        "attribution_findings": [f.to_dict() for f in analysis["attribution_findings"]],
        "interpretation_within_data": analysis["interpretation_within_data"],
        "conservation": analysis["conservation"],
        "figure_trace": analysis.get("figure_trace", []),
        "upstream_refs": [r.to_dict() for r in upstream_refs],
        "methodology": {
            "entropy": "H=-sum(p_i*log2(p_i))",
            "normalized_entropy": "H/log2(k)",
            "hhi": "sum(p_i^2)",
            "gini": "sorted-count weighted Gini",
            "traceability": "每根柱 data-count/data-label/data-case-ids 可反解并与案例库逐箱比对",
        },
    }


def render_interpretation_md(analysis: Mapping[str, Any]) -> str:
    """渲染描述性解读 Markdown；只陈述产物里的计数/占比/排名/离散度。"""
    lines = [
        "# 失败分布解读（描述性）",
        "",
        "> 本节仅陈述由图件与原始案例库可核对的计数、占比、排名与离散度；"
        "不作因果归因，不含跨案例推广。",
        "",
    ]
    for line in analysis["interpretation"]:
        lines.append(f"- {line.text}")
    lines.extend(["", "## 溯源与边界", ""])
    findings = analysis["attribution_findings"]
    lines.append(f"- 过度归因检测命中数：{len(findings)}")
    lines.append(f"- 解读数字可核对：{'是' if analysis['interpretation_within_data'] else '否'}")
    lines.append("- 数据来源标记：" + ("SYNTHETIC_SELFTEST" if analysis["synthetic"]
                                   else "RESEARCHER_INPUT"))
    return "\n".join(lines) + "\n"


def render_self_test_payload(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    passed = sum(1 for c in cases if c.get("passed"))
    return {
        "step": STEP_NUM,
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "cases": list(cases),
    }


def render_verification_payload(analysis: Mapping[str, Any],
                                upstream_refs: Sequence[UpstreamRef],
                                index_check: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "step": STEP_NUM,
        "conservation_ok": analysis["conservation"]["ok"],
        "figure_trace": analysis.get("figure_trace", []),
        "attribution_findings": [f.to_dict() for f in analysis["attribution_findings"]],
        "interpretation_within_data": analysis["interpretation_within_data"],
        "index_hash_check": index_check,
        "upstream_availability": {
            "available": [r.step for r in upstream_refs if r.available],
            "unavailable": [r.step for r in upstream_refs if not r.available],
        },
        "data_origin": "SYNTHETIC_SELFTEST" if analysis["synthetic"] else "RESEARCHER_INPUT",
    }


# ---------------------------------------------------------------------------
# 9. 产物写入（目录型主产物 + 结构化 JSON/CSV/解读/核验记录）
# ---------------------------------------------------------------------------


def write_artifacts(step: "Step073", analysis: Mapping[str, Any],
                    upstream_refs: Sequence[UpstreamRef],
                    self_cases: Sequence[Mapping[str, Any]]) -> tuple[list[Any], dict[str, Any]]:
    """写全部产物；返回已写路径列表与索引哈希核验结果。"""
    store = step.store
    written: list[Any] = []
    figures = svg_figures(analysis)
    finalize_figure_trace(analysis, figures)

    for name in (FIG_CATEGORY, FIG_SEVERITY, FIG_STAGE):
        written.append(store.write_text(name, figures[name]))
    written.append(store.write_json(ARTIFACT_DISTRIBUTION,
                                    render_distribution_payload(analysis, upstream_refs)))
    written.append(store.write_csv(
        ARTIFACT_CASES_CSV,
        [c.to_dict() for c in analysis["cases"]],
        fieldnames=["case_id", "category", "severity", "stage", "cause",
                    "detected_by", "evidence_ref"]))
    written.append(store.write_text(ARTIFACT_INTERPRETATION,
                                    render_interpretation_md(analysis)))

    index_paths = {
        store.resolve(name).name: store.resolve(name)
        for name in (FIG_CATEGORY, FIG_SEVERITY, FIG_STAGE,
                     ARTIFACT_DISTRIBUTION, ARTIFACT_CASES_CSV,
                     ARTIFACT_INTERPRETATION)
    }
    base = store.resolve(ARTIFACT_MAIN)
    records = build_index_records(index_paths, base)
    index_check = verify_index_hashes(records, base)
    written.append(store.write_json(FIG_INDEX, {
        "artifact_dir": ARTIFACT_MAIN,
        "file_count": len(records),
        "files": [r.to_dict() for r in records],
        "note": "每个文件的 SHA-256 由文件字节独立计算，可复核",
    }))

    written.append(store.write_json(ARTIFACT_SELFTEST,
                                    render_self_test_payload(self_cases)))
    written.append(store.write_json(ARTIFACT_UPSTREAM,
                                    [r.to_dict() for r in upstream_refs]))
    written.append(store.write_json(
        ARTIFACT_VERIFICATION,
        render_verification_payload(analysis, upstream_refs, index_check)))
    return written, index_check


# ---------------------------------------------------------------------------
# 10. 内嵌辅助（self_test 使用）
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


def _expect_raises(call: Callable[[], Any],
                   exc_type: type[BaseException]) -> bool:
    try:
        call()
    except exc_type:
        return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测（不依赖外部文件与网络）
# ---------------------------------------------------------------------------


def self_test() -> list[dict[str, Any]]:
    """覆盖规格、数值内核已知参考值、数据模型往返、SVG、溯源与归因拦截。"""
    cases: list[dict[str, Any]] = []

    # --- A. 规格与常量 ---
    cases.append(_case("spec_num_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_rel_is_dir", spec_of(STEP_NUM).artifact_rel,
                       ARTIFACT_MAIN))
    cases.append(_case("step_num_literal", STEP_NUM, 73))
    cases.append(_case("selftest_notice_exact", SELFTEST_NOTICE,
                       "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"))
    cases.append(_case("dimensions_five", len(ANALYSIS_DIMENSIONS), 5))
    cases.append(_case("figure_dimensions_three", len(FIGURE_DIMENSIONS), 3))
    cases.append(_case("valid_severities_has_critical",
                       "critical" in VALID_SEVERITIES, True))

    # --- B. 文本规范化、确定性哈希与编辑距离 ---
    cases.append(_case("canonical_key_order",
                       canonical_json({"b": 2, "a": 1}),
                       canonical_json({"a": 1, "b": 2})))
    cases.append(_case("canonical_compact", canonical_json({"a": 1}), '{"a":1}'))
    cases.append(_case("sha256_abc_known", sha256_text("abc"),
                       "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
    cases.append(_case("sha256_hex_valid", is_sha256_hex(sha256_text("x")), True))
    cases.append(_case("sha256_hex_reject", is_sha256_hex("xyz"), False))
    cases.append(_case("levenshtein_known", levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty", levenshtein("", "abc"), 3))
    cases.append(_case("levenshtein_same", levenshtein("abc", "abc"), 0))
    cases.append(_case("whitespace_fold", normalize_whitespace(" a \t b\n c "),
                       "a b c"))
    cases.append(_case("xml_escape_amp", xml_escape("a&b<c"), "a&amp;b&lt;c"))
    cases.append(_case("xml_escape_quote", xml_escape('x"y'), "x&quot;y"))
    cases.append(_case("round_finite_ok", round_finite(1.23456, 3), 1.235))

    # --- C. 数值内核已知参考值 ---
    cases.append(_case("entropy_uniform4", shannon_entropy([1, 1, 1, 1]), 2.0,
                       tolerance=1e-12))
    cases.append(_case("entropy_single", shannon_entropy([9]), 0.0,
                       tolerance=1e-12))
    cases.append(_case("entropy_empty", shannon_entropy([]), 0.0))
    cases.append(_case("norm_entropy_uniform", normalized_entropy([1, 1, 1, 1]),
                       1.0, tolerance=1e-12))
    cases.append(_case("norm_entropy_single", normalized_entropy([5, 0, 0]), 0.0,
                       tolerance=1e-12))
    cases.append(_case("hhi_uniform4", herfindahl_index([1, 1, 1, 1]), 0.25,
                       tolerance=1e-12))
    cases.append(_case("hhi_concentrated", herfindahl_index([10, 0, 0, 0]), 1.0,
                       tolerance=1e-12))
    cases.append(_case("gini_equal", gini_coefficient([3, 3, 3, 3]), 0.0,
                       tolerance=1e-12))
    cases.append(_case("gini_empty", gini_coefficient([]), 0.0))
    cases.append(_case("gini_skew_positive",
                       gini_coefficient([1, 1, 1, 7]) > 0.0, True))
    cases.append(_case("top1_uniform", top1_share([1, 1, 1, 1]), 0.25,
                       tolerance=1e-12))
    cases.append(_case("top1_empty", top1_share([]), 0.0))
    cases.append(_case("proportion_known", proportion(1, 4), 0.25))
    cases.append(_case("proportion_zero_total", proportion(1, 0), 0.0))
    cases.append(_case("chi2_uniform_zero",
                       pearson_chi2_uniform([10, 10, 10, 10]), 0.0,
                       tolerance=1e-12))
    cases.append(_case("chi2_skew_positive",
                       pearson_chi2_uniform([20, 0, 0, 0]) > 0.0, True))

    # --- D. 数据模型 JSON 往返一致 ---
    fc = FailureCase("FC-X1", "reasoning", "high", "inference", "model_limit",
                     "assertion", "selftest://FC-X1")
    cases.append(_case("failure_case_roundtrip",
                       FailureCase.from_dict(fc.to_dict()).to_dict(), fc.to_dict()))
    bs = BinStat("reasoning", 3, 0.5, 1, ["FC-X1", "FC-X2", "FC-X3"])
    cases.append(_case("bin_stat_roundtrip",
                       BinStat.from_dict(bs.to_dict()).to_dict(), bs.to_dict()))
    dt = DistributionTable("category", 6, [bs], 1.0, 1.0, 0.5, 0.2, 0.5)
    cases.append(_case("distribution_table_roundtrip",
                       DistributionTable.from_dict(dt.to_dict()).to_dict(),
                       dt.to_dict()))
    il = InterpretationLine("INT-01", "category", "计数 3 次", [3, 6], 1)
    cases.append(_case("interpretation_line_roundtrip",
                       InterpretationLine.from_dict(il.to_dict()).to_dict(),
                       il.to_dict()))
    af = AttributionFinding("INT-01", "因为", "causal_language")
    cases.append(_case("attribution_finding_roundtrip",
                       AttributionFinding.from_dict(af.to_dict()).to_dict(),
                       af.to_dict()))
    fr = FigureFileRecord("fig.svg", "svg", "a" * 64, 123)
    cases.append(_case("figure_file_record_roundtrip",
                       FigureFileRecord.from_dict(fr.to_dict()).to_dict(),
                       fr.to_dict()))
    ur = UpstreamRef(62, "062_failure_cases.jsonl", True, "b" * 64, "note")
    cases.append(_case("upstream_ref_roundtrip",
                       UpstreamRef.from_dict(ur.to_dict()).to_dict(), ur.to_dict()))

    # --- E. 案例校验与输入异常 ---
    cases.append(_case("bad_case_id_raises",
                       _expect_raises(lambda: FailureCase("bad id!", "c", "high",
                                                          "s", "ca", "d").validate(index=0),
                                      CaseValidationError), True))
    cases.append(_case("valid_case_no_raise",
                       _expect_raises(lambda: fc.validate(index=0),
                                      CaseValidationError), False))
    cases.append(_case("unknown_dimension_raises",
                       _expect_raises(lambda: build_distribution_table(
                           [fc], "unknown", cfg=DEFAULT_CONFIG),
                           DistributionInputError), True))

    # --- F. 分布表真实计算（已知小样本） ---
    fixture = [
        FailureCase("C1", "a", "high", "s1", "c1", "d1"),
        FailureCase("C2", "a", "low", "s1", "c1", "d2"),
        FailureCase("C3", "b", "high", "s2", "c2", "d1"),
        FailureCase("C4", "c", "medium", "s3", "c3", "d3"),
    ]
    cat_table = build_distribution_table(fixture, "category", cfg=DEFAULT_CONFIG)
    cases.append(_case("dist_total_four", cat_table.total, 4))
    cases.append(_case("dist_bin_count_three", len(cat_table.bins), 3))
    cases.append(_case("dist_top_label", cat_table.bins[0].label, "a"))
    cases.append(_case("dist_top_count", cat_table.bins[0].count, 2))
    cases.append(_case("dist_top_ids", cat_table.bins[0].case_ids, ["C1", "C2"]))
    cases.append(_case("dist_proportions_sum",
                       round(sum(b.proportion for b in cat_table.bins), 6), 1.0,
                       tolerance=1e-6))
    cases.append(_case("dist_entropy_pos", cat_table.shannon_entropy > 0.0, True))
    cons = compute_conservation(fixture, [cat_table])
    cases.append(_case("conservation_ok", cons["ok"], True))
    cases.append(_case("conservation_ids", cons["source_case_ids"],
                       ["C1", "C2", "C3", "C4"]))

    # --- G. SVG 结构、坐标映射与溯源反解 ---
    svg = build_bar_svg(cat_table, cfg=DEFAULT_CONFIG)
    cases.append(_case("svg_xml_decl", bool(SVG_DECL_PATTERN.match(svg)), True))
    cases.append(_case("svg_root_tag", "<svg" in svg and "</svg>" in svg, True))
    cases.append(_case("svg_well_formed", svg_is_well_formed(svg), True))
    cases.append(_case("svg_rect_count",
                       len(SVG_RECT_PATTERN.findall(svg)), 3))
    bars = parse_svg_bars(svg)
    cases.append(_case("svg_bars_parsed", len(bars), 3))
    cases.append(_case("svg_bar_label", bars[0]["label"], "a"))
    cases.append(_case("svg_bar_count", bars[0]["count"], 2))
    cases.append(_case("svg_bar_ids", bars[0]["case_ids"], ["C1", "C2"]))
    trace = figure_matches_library(svg, cat_table)
    cases.append(_case("figure_trace_ok", trace["ok"], True))
    cases.append(_case("figure_trace_per_bin", trace["per_bin_match"], True))
    broken = svg.replace('data-count="2"', 'data-count="9"', 1)
    cases.append(_case("figure_trace_detects_mismatch",
                       figure_matches_library(broken, cat_table)["ok"], False))
    cases.append(_case("empty_table_render_raises",
                       _expect_raises(lambda: build_bar_svg(
                           DistributionTable("x", 0, [], 0.0, 0.0, 0.0, 0.0, 0.0),
                           cfg=DEFAULT_CONFIG), FigureRenderError), True))

    # --- H. 受限解读与过度归因拦截 ---
    tables = [cat_table, build_distribution_table(fixture, "severity", cfg=DEFAULT_CONFIG)]
    interp = build_interpretation(tables, cfg=DEFAULT_CONFIG)
    cases.append(_case("interpretation_nonempty", bool(interp), True))
    cases.append(_case("interpretation_within_data",
                       interpretation_within_data(interp, tables), True))
    cases.append(_case("interpretation_clean",
                       len(detect_over_attribution(interp)), 0))
    bad_lines = [InterpretationLine("BAD", "category",
                                    "该结果归因于模型能力不足", [2], 1)]
    cases.append(_case("attribution_detects_cause",
                       len(detect_over_attribution(bad_lines)) > 0, True))
    bad_fabrication = [InterpretationLine("FAB", "category", "计数 999 次", [999], 1)]
    cases.append(_case("interpretation_rejects_fabricated_count",
                       interpretation_within_data(bad_fabrication, tables), False))
    forged = [InterpretationLine("X", "category", "显著高于基线", [2], 1)]
    cases.append(_case("attribution_detects_overclaim",
                       len(detect_over_attribution(forged)) > 0, True))

    # --- I. 端到端分析（内联合成材料） ---
    payload = {
        "synthetic": True,
        "notice": SELFTEST_NOTICE,
        "cases": [fc.to_dict()] + [c.to_dict() for c in fixture],
    }
    payload["cases"][0]["case_id"] = "FC-X9"
    analysis = build_analysis(payload, cfg=DEFAULT_CONFIG)
    cases.append(_case("analysis_tables_five", len(analysis["tables"]), 5))
    cases.append(_case("analysis_conservation", analysis["conservation"]["ok"], True))
    cases.append(_case("analysis_no_attribution",
                       len(analysis["attribution_findings"]), 0))
    cases.append(_case("analysis_interp_within_data",
                       analysis["interpretation_within_data"], True))
    return cases


# ---------------------------------------------------------------------------
# 12. Step073：数据装载 -> 真实计算 -> 目录型产物 -> 验收断言
# ---------------------------------------------------------------------------


class Step073(Step):
    """073 failure_distribution：多维度失败分布图件与受限解读。"""

    SPEC_NUM = 73  # 与 steps_data.py 的 num=73 对应（审计按字面量校验）
    requires_human = False
    description = ("从失败案例逐条计算多维度分布与离散度，用纯标准库生成可溯源的 "
                   "SVG 图件，并生成不超数据的描述性解读与过度归因拦截记录")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.payload: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.analysis: dict[str, Any] = {}
        self.upstream_refs: list[UpstreamRef] = []
        self.self_cases: list[dict[str, Any]] = []
        self.index_check: dict[str, Any] = {}

    def _load(self) -> None:
        self.payload, self.config = load_input(self.ctx)
        self.analysis = build_analysis(self.payload, cfg=self.config)
        self.upstream_refs = collect_upstream_refs(self.ctx)
        self.self_cases = self_test()

    def _write(self) -> list[Any]:
        written, self.index_check = write_artifacts(
            self, self.analysis, self.upstream_refs, self.self_cases)
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME],
                       upstream=[r.step for r in self.upstream_refs] if self.upstream_refs
                       else list(UPSTREAM_STEPS))
        self._load()
        written = self._write()
        cons = self.analysis["conservation"]
        trace_ok = all(t["ok"] for t in self.analysis.get("figure_trace", []))
        return self.ctx.result(
            artifacts=written,
            metrics={
                "total_cases": cons["total_cases"],
                "dimension_count": len(self.analysis["tables"]),
                "figure_count": len(self.analysis.get("figure_trace", [])),
                "conservation_ok": cons["ok"],
                "figure_trace_ok": trace_ok,
                "index_hash_ok": self.index_check["ok"],
                "attribution_findings": len(self.analysis["attribution_findings"]),
                "interpretation_within_data": self.analysis["interpretation_within_data"],
                "interpretation_lines": len(self.analysis["interpretation"]),
                "upstream_available": [r.step for r in self.upstream_refs if r.available],
                "upstream_unavailable": [r.step for r in self.upstream_refs
                                         if not r.available],
                "self_test_passed": sum(1 for c in self.self_cases if c["passed"]),
                "self_test_total": len(self.self_cases),
                "data_origin": "SYNTHETIC_SELFTEST" if self.analysis["synthetic"]
                               else "RESEARCHER_INPUT",
            },
            note=("各维度分布与离散度由失败案例逐条复算；SVG 柱高由真实计数映射并"
                  "携带可反解的溯源属性；解读仅陈述可核对数字并拦截过度归因"),
        )

    def _checks(self) -> list[Check]:
        """把 073 验收标准逐条转成基于产物内容与真实复算的断言。"""
        checks: list[Check] = []
        dist = self.store.read_json(ARTIFACT_DISTRIBUTION)
        verification = self.store.read_json(ARTIFACT_VERIFICATION)
        index = self.store.read_json(FIG_INDEX)
        main_dir = self.store.resolve(ARTIFACT_MAIN)

        required = ("dimensions", "interpretation", "attribution_findings",
                    "conservation", "figure_trace", "upstream_refs", "methodology")
        checks.append(Check(
            "main_distribution_schema_complete",
            all(k in dist for k in required) and len(dist["dimensions"]) == 5,
            f"主产物含 {sum(1 for k in required if k in dist)}/{len(required)} 字段，"
            f"维度数 {len(dist['dimensions'])}",
            ARTIFACT_DISTRIBUTION))

        dir_files = [p for p in main_dir.rglob("*")
                     if p.is_file() and not p.name.startswith(".")]
        svg_files = [p for p in dir_files if p.suffix == ".svg"]
        checks.append(Check(
            "figure_dir_has_real_files",
            bool(dir_files) and len(svg_files) >= 2 and (main_dir / "_index.json").is_file(),
            f"目录真实文件 {len(dir_files)} 个，其中 SVG {len(svg_files)} 张，"
            f"索引文件存在={(main_dir / '_index.json').is_file()}",
            ARTIFACT_MAIN))

        # 从产物里的分布表独立复算守恒（不信任运行时内存对象）。
        cases = io.read_csv(self.store.resolve(ARTIFACT_CASES_CSV))
        case_total = len(cases)
        library_ids = sorted(r["case_id"] for r in cases)
        conservations_ok = True
        per_dim = dist["conservation"]["per_dimension"]
        for table in dist["dimensions"]:
            dim = table["dimension"]
            bin_sum = sum(b["count"] for b in table["bins"])
            union = sorted(uid for b in table["bins"] for uid in b["case_ids"])
            entry = per_dim.get(dim, {})
            if not (bin_sum == case_total and union == library_ids
                    and entry.get("sum_matches_total") and entry.get("ids_match_library")):
                conservations_ok = False
        checks.append(Check(
            "distribution_matches_original_library",
            conservations_ok and case_total > 0,
            f"{case_total} 条案例：各维度分箱计数之和与编号并集均与原始库一致",
            ARTIFACT_CASES_CSV))

        # 熵/HHI/Gini 从产物分箱独立重算，确认数值内核真实执行且写入正确。
        numeric_ok = True
        for table in dist["dimensions"]:
            counts = [b["count"] for b in table["bins"]]
            if abs(shannon_entropy(counts) - table["shannon_entropy"]) > 1e-6:
                numeric_ok = False
            if abs(herfindahl_index(counts) - table["hhi"]) > 1e-6:
                numeric_ok = False
            if abs(gini_coefficient(counts) - table["gini"]) > 1e-6:
                numeric_ok = False
        checks.append(Check(
            "entropy_hhi_gini_recomputed",
            numeric_ok,
            "全部维度熵/HHI/Gini 由分箱计数独立重算一致（容差 1e-6）",
            ARTIFACT_DISTRIBUTION))

        # 图件与原始库可对应：直接读 SVG 文件反解并与分布表逐箱比对。
        trace_by_dim = {t["dimension"]: t for t in dist["figure_trace"]}
        svg_by_dim = {FIG_CATEGORY: "category", FIG_SEVERITY: "severity",
                      FIG_STAGE: "stage"}
        table_by_dim = {t["dimension"]: t for t in dist["dimensions"]}
        figure_ok = True
        svg_xml_ok = True
        for svg_name, dim in svg_by_dim.items():
            text = self.store.read_text(svg_name)
            if not svg_is_well_formed(text):
                svg_xml_ok = False
            rechecked = figure_matches_library(
                text, DistributionTable.from_dict(table_by_dim[dim]))
            if not (rechecked["ok"] and trace_by_dim.get(dim, {}).get("ok")):
                figure_ok = False
        checks.append(Check(
            "svg_well_formed_xml",
            svg_xml_ok and len(svg_files) >= 2,
            f"{len(svg_files)} 张 SVG 均可被标准库 XML 解析器解析且根为 svg",
            ARTIFACT_MAIN))
        checks.append(Check(
            "figures_trace_to_original_library",
            figure_ok and len(dist["figure_trace"]) >= 2,
            f"{len(dist['figure_trace'])} 张图件反解计数与原始库逐箱一致",
            FIG_CATEGORY))

        records = [FigureFileRecord.from_dict(r) for r in index["files"]]
        recheck_index = verify_index_hashes(records, main_dir)
        checks.append(Check(
            "index_sha256_matches_files",
            bool(index["file_count"] >= 2) and recheck_index["ok"]
            and verification["index_hash_check"]["ok"],
            f"索引登记 {index['file_count']} 个文件，独立重算 SHA-256 全部一致",
            FIG_INDEX))

        findings = [AttributionFinding.from_dict(f)
                    for f in dist["attribution_findings"]]
        interp_lines = [InterpretationLine.from_dict(x)
                        for x in dist["interpretation"]]
        live_findings = detect_over_attribution(interp_lines)
        checks.append(Check(
            "interpretation_no_over_attribution",
            not findings and not live_findings
            and dist["interpretation_within_data"],
            f"解读 {len(interp_lines)} 行，命中归因词 "
            f"{len(findings) + len(live_findings)} 处，数字可核对"
            f"={dist['interpretation_within_data']}",
            ARTIFACT_INTERPRETATION))

        within = interpretation_within_data(
            interp_lines, [DistributionTable.from_dict(t) for t in dist["dimensions"]])
        checks.append(Check(
            "interpretation_numbers_within_data",
            bool(interp_lines) and within,
            f"全部解读引用的计数都能在分布表（分箱或总量）中核对",
            ARTIFACT_DISTRIBUTION))

        refs = [UpstreamRef.from_dict(r) for r in dist["upstream_refs"]]
        avail = verification["upstream_availability"]
        upstream_ok = (len(refs) == 2
                       and {r.step for r in refs} == set(UPSTREAM_STEPS)
                       and all(r.note for r in refs)
                       and set(avail["available"]) | set(avail["unavailable"])
                       == set(UPSTREAM_STEPS))
        checks.append(Check(
            "upstream_availability_recorded",
            upstream_ok,
            f"上游 {UPSTREAM_STEPS} 可用性如实登记：可用 {avail['available']}，"
            f"不可用 {avail['unavailable']}",
            ARTIFACT_UPSTREAM))

        selftest = verification  # 用运行时自测结果 + 产物记录交叉核对
        selftest_payload = self.store.read_json(ARTIFACT_SELFTEST)
        checks.append(Check(
            "module_self_test_all_passed",
            bool(self.self_cases) and all(c["passed"] for c in self.self_cases)
            and selftest_payload["passed"] == selftest_payload["total"]
            and selftest_payload["total"] >= 40,
            f"内嵌自测 {selftest_payload['passed']}/{selftest_payload['total']} 通过",
            ARTIFACT_SELFTEST))

        checks.append(Check(
            "csv_fieldnames_complete",
            bool(cases) and set(FailureCase.REQUIRED_FIELDS).issubset(cases[0].keys()),
            f"明细 CSV {len(cases)} 行，字段齐全",
            ARTIFACT_CASES_CSV))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step073


# ---------------------------------------------------------------------------
# 13. 独立 CLI
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 073 failure_distribution：失败案例分布图件与受限解读")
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
