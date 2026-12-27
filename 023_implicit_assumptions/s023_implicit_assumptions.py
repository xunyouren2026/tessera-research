# -*- coding: utf-8 -*-
"""步骤 023/100 · implicit_assumptions（隐含假设识别与影响分析）。

规格（唯一来源：项目根 steps_data.py 的 num=23 条目，本模块不复制假规格）：
    职责  : 识别被默认接受但未检验的假设
    输入  : 021/022
    输出  : 隐含假设清单
    产物  : outputs/023_assumptions.md
    验收  : 每条假设注明「谁默认接受」「从未被检验的证据」；与主问题相关

SKILL.md 把本步定位为「阶段二：系统性文献综述」中的假设审计（F2），明确要求
每条假设给出「谁默认接受」「从未被检验的证据」，且必须与主问题相关，并引用
文献中的默认用法作证据。本模块据此落地为一件真实、有限、可验证的软件工作：
把「假设条目 + 原文引句 + 依赖边」变成带 schema、带分类体系、带可解释触发
规则、带来源逐字校验、带假设-论断依赖有向图、带可检验性/影响分级、带矛盾
对检测、带显式/隐含区分、带「待核」降级的结构化清单。

它明确不做、也绝不伪装做的事：
    * 不代替研究者想出假设。假设陈述、谁默认接受、从未被检验的证据、原文
      引句、依赖边必须来自 selftest_inputs/023_input.json（自检）或
      inputs/023_input.json（真实）；缺输入即由框架抛 EvidenceError 阻塞。
    * 不臆断证据不足的条目。来源引句未在给定原文中逐字命中、或缺少关键字段、
      或缺少可解释触发词时，状态一律标为「待核」并写明理由，程序不补齐、
      不猜测、不把它写成已确认的假设。
    * 不把「规则命中」谎称为「已证明假设不成立」。规则引擎只给出可解释的
      触发词与分类，最终判读保留给研究者；程序不代替人工下研究判定。
    * 不代替人工判定「是否与主问题相关」。相关性来自录入字段，程序如实记录。
    * 不把合成自检材料冒充真实科研证据。自检模式每个产物都携带
      data_origin=SYNTHETIC_SELFTEST 与合成声明。

模块自包含：除执行框架 research_agent.core / io / spec 外不依赖第三方包。
文本规范化、中英分词、触发词规则引擎、逐字定位、有向图环检测与拓扑排序
（Kahn + 最小堆稳定序）、传递闭包、可检验性分级、影响范围评估、矛盾对
检测、显式/隐含区分、多格式渲染与确定性自测，全部在本文件内用标准库
真实实现。可直接单跑：

    python 023_implicit_assumptions/s023_implicit_assumptions.py --self-test
    python 023_implicit_assumptions/s023_implicit_assumptions.py --list-tests
    python 023_implicit_assumptions/s023_implicit_assumptions.py --selftest
    python -m research_agent run 023 --selftest
"""
from __future__ import annotations

import argparse
import heapq
import json
import math
import re
import sys
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

# 本实现文件位于步骤自己的文件夹内（023_implicit_assumptions/），不是 Python 包。
# 加入项目根，使 `python 023_implicit_assumptions/s023_...py --self-test`
# 独立运行时仍能导入 research_agent 框架（照抄 001 标杆的引导块）。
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
# 0. 常量与编译期正则
# ---------------------------------------------------------------------------

STEP_NUM = 23
SLUG = "implicit_assumptions"

# 主产物名严格取自规格，避免文档写一套、代码写另一套。
ARTIFACT_MD = spec_of(STEP_NUM).artifact_rel
ARTIFACT_JSON = "023_assumptions.json"
ARTIFACT_CSV = "023_assumptions.csv"
ARTIFACT_GRAPH = "023_dependency_graph.json"
ARTIFACT_RULES_CSV = "023_rule_hits.csv"
ARTIFACT_CONTRADICTIONS = "023_contradictions.json"
ARTIFACT_SELFTEST = "023_self_test.json"
ARTIFACT_VERIFICATION = "023_verification.json"
INPUT_NAME = "023_input"

SELFTEST_NOTICE = "SYNTHETIC SELF-TEST MATERIAL - NOT RESEARCH EVIDENCE"

# ---- 假设分类体系 -----------------------------------------------------------
CATEGORIES = (
    "distributional", "measurement", "methodological", "independence",
    "temporal", "generalization", "missing_data", "causal", "definitional",
    "statistical", "resource", "unclassified",
)
CATEGORY_LABELS = {
    "distributional": "分布与数据生成前提",
    "measurement": "测量与标注口径前提",
    "methodological": "方法与实现前提",
    "independence": "独立性与相关结构前提",
    "temporal": "时间与稳定性前提",
    "generalization": "泛化与异质性前提",
    "missing_data": "缺失与数据完整性前提",
    "causal": "因果识别前提",
    "definitional": "概念与定义前提",
    "statistical": "统计推断前提",
    "resource": "算力与资源前提",
    "unclassified": "未归类（需人工补充）",
}

# ---- 其余枚举 ---------------------------------------------------------------
EXPLICITNESS_LEVELS = ("explicit", "implicit", "mixed", "unspecified")
TESTABILITY_LEVELS = ("directly_testable", "proxy_testable",
                      "conditional", "untestable_current")
IMPACT_LEVELS = ("local", "moderate", "broad", "critical")
STATUS_LEVELS = ("registered", "pending_review", "contradicted")
POLARITIES = ("affirm", "negate", "unknown")
EDGE_KINDS = ("supports", "depends_on", "inhibits")
DIRECTIONS = ("implicit", "explicit", "negation")

PENDING_STATUS = "pending_review"
PENDING_LABEL = "待核"

# ---- 方法学参数默认值（均可被 ctx.config_value() 覆盖） --------------------
DEFAULT_MIN_STATEMENT_CHARS = 4
DEFAULT_MIN_QUOTE_CHARS = 3
DEFAULT_MIN_RULE_HITS = 1
DEFAULT_IMPACT_BROAD_MIN = 2
DEFAULT_IMPACT_CRITICAL_MIN = 4
DEFAULT_CONTRADICTION_MIN_HITS = 1
DEFAULT_TESTABILITY_DIRECT = 0.80
DEFAULT_TESTABILITY_PROXY = 0.50
DEFAULT_TESTABILITY_CONDITIONAL = 0.25

# ---- 编译期正则 -------------------------------------------------------------
WHITESPACE_RE = re.compile(r"\s+", re.UNICODE)
CJK_RE = re.compile(r"[\u3400-\u9fff]")
WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
PUNCTUATION_TABLE = str.maketrans(
    {c: " " for c in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"})
NEGATION_RE = re.compile(
    r"未|没有|尚未|从不|不加|忽略|未做|无法|no\s|not\s|without\s|never",
    re.IGNORECASE)
TEST_MARKER_RE = re.compile(
    r"检验|验证|检查|核对|测|test|verify|check|validate|漂移|一致性|稳健",
    re.IGNORECASE)

STOPWORDS = frozenset({
    "a", "an", "the", "of", "and", "or", "on", "in", "for", "to", "with",
    "by", "from", "at", "is", "are", "be", "as", "we", "our", "this",
    "的", "与", "和", "及", "在", "对", "中", "一个", "是",
})

# ---- 反义词对（矛盾检测的语义线索，对称使用） -------------------------------
ANTONYM_PAIRS = (
    ("独立", "相关"), ("一致", "不一致"), ("平稳", "漂移"),
    ("有偏", "无偏"), ("同质", "异质"), ("固定", "变化"),
    ("已知", "未知"), ("相同", "不同"), ("不变", "变化"),
    ("可忽略", "不可忽略"), ("成立", "不成立"), ("稳定", "不稳定"),
)

# ---- 可解释触发词规则引擎 ---------------------------------------------------
# 每条规则 = (rule_id, direction, category_hint, weight, patterns, explanation)
# direction: implicit=默认/隐含线索；explicit=显式陈述线索；negation=从未被检验线索。
# 命中采用字面子串匹配（对中文友好），记录真实字符跨度，便于逐条复核。
TRIGGER_RULES = (
    ("R_IMP_DEFAULT", "implicit", "unclassified", 1.0,
     ("默认", "默认接受", "按默认", "by default", "default"),
     "出现『默认/按默认』措辞，提示该前提被默认接受而未加论证"),
    ("R_IMP_ASSUME", "implicit", "unclassified", 1.0,
     ("假设", "假定", "预设", "we assume", "assume that", "assumed"),
     "出现『假设/假定』措辞，提示存在一个被当作给定的前提"),
    ("R_IMP_TACIT", "implicit", "unclassified", 1.4,
     ("隐含", "tacit", "implicit", "未明说", "不言明", "不言自明"),
     "出现『隐含/未明说』措辞，直接指向未被显式陈述的前提"),
    ("R_IMP_CONVENTION", "implicit", "methodological", 0.9,
     ("惯例", "按惯例", "通常", "约定", "common practice", "convention", "惯常"),
     "出现『惯例/通常/约定』措辞，提示以领域惯例代替检验"),
    ("R_IMP_OBVIOUS", "implicit", "unclassified", 1.1,
     ("显然", "显然地", "obviously", "trivially", "无需证明", "自明", "理所当然"),
     "出现『显然/自明』措辞，提示把待证命题当作不证自明"),
    ("R_IMP_WLOG", "implicit", "methodological", 1.0,
     ("不失一般性", "without loss of generality", "w.l.o.g", "简单起见", "为简便", "为简化"),
     "出现『不失一般性/为简便』措辞，提示为便利而引入的简化前提"),
    ("R_IMP_IGNORE", "implicit", "methodological", 1.0,
     ("忽略", "可忽略", "略去", "忽略不计", "neglect", "ignore", "不计"),
     "出现『忽略/不计』措辞，提示被略去的因素构成隐含前提"),
    ("R_IMP_FIXED", "implicit", "methodological", 0.9,
     ("固定为", "设为", "取为", "固定", "we fix", "set to", "held constant"),
     "出现『固定/设为』措辞，提示被固定住的量本应检验其敏感性"),
    ("R_IMP_IID", "implicit", "independence", 1.2,
     ("独立同分布", "i.i.d", "iid", "相互独立", "同分布", "independent"),
     "出现独立性/同分布措辞，提示样本结构前提"),
    ("R_IMP_STABLE", "implicit", "temporal", 1.1,
     ("不变", "保持稳定", "平稳", "不漂移", "stationary", "stable", "稳定"),
     "出现稳定性措辞，提示时间/分布不变前提"),
    ("R_EXP_EXPLICIT", "explicit", "unclassified", 1.5,
     ("明确假设", "显式假设", "explicitly assume", "we state",
      "stated assumption", "明确声明", "前提如下"),
     "出现『明确假设/显式声明』措辞，提示该前提是显式写出的"),
    ("R_EXP_SECTION", "explicit", "unclassified", 1.2,
     ("假设一节", "assumptions:", "we make the following assumptions", "前提列表", "列明前提"),
     "出现专门的前提章节/列表措辞，提示结构化显式陈述"),
    ("R_NEG_UNTESTED", "negation", "unclassified", 0.8,
     ("未检验", "从未检验", "未做", "没有检验", "尚未验证", "未验证",
      "not tested", "untested", "not verified", "未报告"),
     "出现『未检验/未做/未报告』措辞，提示该前提从未被检验"),
    ("R_NEG_NO_EVIDENCE", "negation", "unclassified", 0.7,
     ("无证据", "缺少证据", "证据不足", "no evidence", "not reported", "缺少佐证"),
     "出现『无证据/证据不足』措辞，提示缺少支撑材料"),
)


# ---------------------------------------------------------------------------
# 1. 领域异常：区分"输入不合规"与"程序错误"
# ---------------------------------------------------------------------------


class AssumptionSchemaError(ValueError):
    """假设条目不符合 schema（字段类型/枚举越界）。"""


class ClassificationError(ValueError):
    """分类体系取值非法（类别/显式性/可检验性/影响/状态）。"""


class SourceBindingError(ValueError):
    """来源定位无法绑定到给定语料或引句不合规。"""


class GraphError(ValueError):
    """依赖有向图构造失败（节点/边引用非法）。"""


class RuleEngineError(ValueError):
    """触发词规则表或扫描输入不合规。"""


class SelfTestFailure(AssertionError):
    """内嵌确定性自测未通过。"""


# ---------------------------------------------------------------------------
# 2. 通用小工具（全部真实使用于后续算法）
# ---------------------------------------------------------------------------


def _as_str(value: Any) -> str:
    """把任意输入安全地转成字符串；None -> 空串。"""
    return "" if value is None else str(value)


def _as_int(value: Any, default: int = 0) -> int:
    """把输入转成 int；不可解析时返回默认值（仅用于缺字段容错，不猜结论）。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    """把输入转成 float；不可解析时返回默认值。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any, default: bool = False) -> bool:
    """把常见布尔写法（含字符串）解析为 bool。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "是", "y")
    if value is None:
        return default
    return bool(value)


def _as_list(value: Any) -> list[Any]:
    """把输入转成 list；非序列返回空列表。"""
    return list(value) if isinstance(value, (list, tuple)) else []


def _as_dict(value: Any) -> dict[str, Any]:
    """把输入转成 dict；非映射返回空字典。"""
    return dict(value) if isinstance(value, Mapping) else {}


def round6(value: float) -> float:
    """统一保留 6 位小数，保证 JSON 往返与渲染数值一致。"""
    return round(float(value), 6)


def clamp(value: float, low: float, high: float) -> float:
    """把数值限制在 [low, high] 区间。"""
    return max(low, min(high, float(value)))


def safe_ratio(numerator: float, denominator: float) -> float:
    """分母为零时返回 0.0，避免除零异常（用于可复算比例）。"""
    return float(numerator) / float(denominator) if denominator else 0.0


def normalize_whitespace(text: Any) -> str:
    """折叠所有 Unicode 空白为单个 ASCII 空格。"""
    return " ".join(str(text or "").split())


def fold_unicode(text: Any) -> str:
    """NFKD 分解、去组合符号、小写，用于跨写法比较。"""
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def tokenize(text: Any) -> list[str]:
    """中英混合分词：CJK 按字切，拉丁按词切，标点转空格，去停用词。"""
    folded = fold_unicode(text).translate(PUNCTUATION_TABLE)
    tokens: list[str] = []
    buffer: list[str] = []
    for char in folded:
        if CJK_RE.match(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum():
            buffer.append(char)
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return [t for t in tokens if t and t not in STOPWORDS]


def token_set(text: Any) -> set[str]:
    """分词后的词元集合，用于 Jaccard 相似度。"""
    return set(tokenize(text))


def token_jaccard(left: Any, right: Any) -> float:
    """两个文本词元集合的 Jaccard 相似度，范围 [0,1]。"""
    a, b = token_set(left), token_set(right)
    if not a and not b:
        return 1.0
    union = a | b
    return safe_ratio(len(a & b), len(union)) if union else 0.0


def levenshtein(left: Any, right: Any) -> int:
    """标准动态规划编辑距离，空间优化到 O(min(m,n))。"""
    a, b = str(left or ""), str(right or "")
    if len(a) < len(b):
        a, b = b, a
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
    return previous[-1]


def normalized_similarity(left: Any, right: Any) -> float:
    """1 - 归一化编辑距离，范围 [0,1]。"""
    a, b = str(left or ""), str(right or "")
    if not a and not b:
        return 1.0
    return max(0.0, 1.0 - safe_ratio(levenshtein(a, b), max(len(a), len(b))))


def linear_percentile(values: Sequence[float], q: float) -> float:
    """线性插值分位数（Type-7 近似）；空序列返回 0.0。"""
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"分位数 q 必须落在 [0,1]，收到 {q!r}")
    ordered = sorted(float(v) for v in values)
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return round6(ordered[0])
    position = q * (len(ordered) - 1)
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return round6(ordered[low])
    fraction = position - low
    return round6(ordered[low] * (1.0 - fraction) + ordered[high] * fraction)


def has_antonym(left: Any, right: Any) -> tuple[bool, tuple[str, str]]:
    """在两个文本中查找对称反义词对；返回 (是否命中, 命中词对)。"""
    a, b = str(left or ""), str(right or "")
    for x, y in ANTONYM_PAIRS:
        if (x in a and y in b) or (y in a and x in b):
            return True, (x, y)
    return False, ("", "")


def _find_all_spans(text: str, needle: str) -> list[tuple[int, int]]:
    """大小写不敏感地找出字面子串的全部出现跨度。"""
    if not needle:
        return []
    lowered = text.lower()
    target = needle.lower()
    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        index = lowered.find(target, start)
        if index < 0:
            break
        spans.append((index, index + len(needle)))
        start = index + len(needle)
    return spans


# ---------------------------------------------------------------------------
# 3. 数据模型（全部带显式 to_dict / from_dict，保证 JSON 往返一致）
# ---------------------------------------------------------------------------


@dataclass
class Passage:
    """一段原文（页码/段落号/文本），是逐字校验的语料单元。"""

    page: int = 0
    paragraph: int = 0
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"page": self.page, "paragraph": self.paragraph,
                "text": self.text}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Passage":
        return cls(page=_as_int(payload.get("page")),
                   paragraph=_as_int(payload.get("paragraph")),
                   text=_as_str(payload.get("text")))


@dataclass
class Document:
    """一篇文献（合成自检里为合成文档），含若干段落。"""

    doc_id: str = ""
    title: str = ""
    passages: list[Passage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"doc_id": self.doc_id, "title": self.title,
                "passages": [p.to_dict() for p in self.passages]}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Document":
        return cls(
            doc_id=_as_str(payload.get("doc_id")),
            title=_as_str(payload.get("title")),
            passages=[Passage.from_dict(x)
                      for x in _as_list(payload.get("passages"))
                      if isinstance(x, Mapping)],
        )


@dataclass
class SourceRef:
    """来源定位与逐字校验结果绑定。"""

    doc_id: str = ""
    page: int = 0
    paragraph: int = 0
    quote: str = ""
    quote_verified: bool = False
    located_offset: int = -1
    matched_text: str = ""
    source_kind: str = "document"

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id, "page": self.page,
            "paragraph": self.paragraph, "quote": self.quote,
            "quote_verified": self.quote_verified,
            "located_offset": self.located_offset,
            "matched_text": self.matched_text,
            "source_kind": self.source_kind,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SourceRef":
        return cls(
            doc_id=_as_str(payload.get("doc_id")),
            page=_as_int(payload.get("page")),
            paragraph=_as_int(payload.get("paragraph")),
            quote=_as_str(payload.get("quote")),
            quote_verified=_as_bool(payload.get("quote_verified")),
            located_offset=_as_int(payload.get("located_offset"), -1),
            matched_text=_as_str(payload.get("matched_text")),
            source_kind=_as_str(payload.get("source_kind")) or "document",
        )


@dataclass
class RuleHit:
    """一次可解释触发词命中：记录规则、命中词、字符跨度与解释。"""

    aid: str = ""
    rule_id: str = ""
    direction: str = ""
    category_hint: str = ""
    trigger: str = ""
    matched: str = ""
    span_start: int = -1
    span_end: int = -1
    weight: float = 0.0
    explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "aid": self.aid, "rule_id": self.rule_id,
            "direction": self.direction, "category_hint": self.category_hint,
            "trigger": self.trigger, "matched": self.matched,
            "span_start": self.span_start, "span_end": self.span_end,
            "weight": self.weight, "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleHit":
        return cls(
            aid=_as_str(payload.get("aid")),
            rule_id=_as_str(payload.get("rule_id")),
            direction=_as_str(payload.get("direction")),
            category_hint=_as_str(payload.get("category_hint")),
            trigger=_as_str(payload.get("trigger")),
            matched=_as_str(payload.get("matched")),
            span_start=_as_int(payload.get("span_start"), -1),
            span_end=_as_int(payload.get("span_end"), -1),
            weight=_as_float(payload.get("weight")),
            explanation=_as_str(payload.get("explanation")),
        )


@dataclass
class Assumption:
    """一条被默认接受但未检验的假设（核心数据模型）。

    字段分三组：
      * 录入字段：aid / statement / accepted_by / evidence_never_tested /
        related_to_main / category / polarity / subject / attribute /
        test_proposal / source / depends_on / supports；
      * 计算字段：explicitness / testability / impact / status /
        rule_hits / explanation / pending_reason / *_score / downstream_count /
        on_critical_path；
      * 校验字段由 SourceRef 承载 quote_verified 等。
    """

    aid: str = ""
    statement: str = ""
    accepted_by: str = ""
    evidence_never_tested: str = ""
    related_to_main: bool = True
    category: str = "unclassified"
    polarity: str = "unknown"
    subject: str = ""
    attribute: str = ""
    test_proposal: str = ""
    source: SourceRef | None = None
    rule_hits: list[RuleHit] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    supports: list[str] = field(default_factory=list)
    explicitness: str = "unspecified"
    testability: str = "untestable_current"
    impact: str = "local"
    status: str = PENDING_STATUS
    pending_reason: str = ""
    impact_score: float = 0.0
    testability_score: float = 0.0
    downstream_count: int = 0
    on_critical_path: bool = False
    explanation: str = ""

    def __post_init__(self) -> None:
        self.aid = _as_str(self.aid).strip()
        self.statement = _as_str(self.statement).strip()
        self.accepted_by = _as_str(self.accepted_by).strip()
        self.evidence_never_tested = _as_str(self.evidence_never_tested).strip()
        self.test_proposal = _as_str(self.test_proposal).strip()
        self.subject = _as_str(self.subject).strip()
        self.attribute = _as_str(self.attribute).strip()
        self.pending_reason = _as_str(self.pending_reason).strip()
        self.explanation = _as_str(self.explanation).strip()
        self.related_to_main = _as_bool(self.related_to_main, False)
        if self.source is None:
            self.source = SourceRef()

    def to_dict(self) -> dict[str, Any]:
        return {
            "aid": self.aid, "statement": self.statement,
            "accepted_by": self.accepted_by,
            "evidence_never_tested": self.evidence_never_tested,
            "related_to_main": self.related_to_main,
            "category": self.category, "polarity": self.polarity,
            "subject": self.subject, "attribute": self.attribute,
            "test_proposal": self.test_proposal,
            "source": self.source.to_dict() if self.source else SourceRef().to_dict(),
            "rule_hits": [h.to_dict() for h in self.rule_hits],
            "depends_on": list(self.depends_on),
            "supports": list(self.supports),
            "explicitness": self.explicitness,
            "testability": self.testability,
            "impact": self.impact, "status": self.status,
            "pending_reason": self.pending_reason,
            "impact_score": round6(self.impact_score),
            "testability_score": round6(self.testability_score),
            "downstream_count": self.downstream_count,
            "on_critical_path": self.on_critical_path,
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Assumption":
        raw_source = payload.get("source")
        source = (SourceRef.from_dict(raw_source)
                  if isinstance(raw_source, Mapping) else SourceRef())
        return cls(
            aid=_as_str(payload.get("aid")),
            statement=_as_str(payload.get("statement")),
            accepted_by=_as_str(payload.get("accepted_by")),
            evidence_never_tested=_as_str(payload.get("evidence_never_tested")),
            related_to_main=_as_bool(payload.get("related_to_main"), True),
            category=_as_str(payload.get("category")) or "unclassified",
            polarity=_as_str(payload.get("polarity")) or "unknown",
            subject=_as_str(payload.get("subject")),
            attribute=_as_str(payload.get("attribute")),
            test_proposal=_as_str(payload.get("test_proposal")),
            source=source,
            rule_hits=[RuleHit.from_dict(h)
                       for h in _as_list(payload.get("rule_hits"))
                       if isinstance(h, Mapping)],
            depends_on=[_as_str(x) for x in _as_list(payload.get("depends_on"))],
            supports=[_as_str(x) for x in _as_list(payload.get("supports"))],
            explicitness=_as_str(payload.get("explicitness")) or "unspecified",
            testability=_as_str(payload.get("testability")) or "untestable_current",
            impact=_as_str(payload.get("impact")) or "local",
            status=_as_str(payload.get("status")) or PENDING_STATUS,
            pending_reason=_as_str(payload.get("pending_reason")),
            impact_score=_as_float(payload.get("impact_score")),
            testability_score=_as_float(payload.get("testability_score")),
            downstream_count=_as_int(payload.get("downstream_count")),
            on_critical_path=_as_bool(payload.get("on_critical_path")),
            explanation=_as_str(payload.get("explanation")),
        )


@dataclass
class DependencyEdge:
    """假设-论断（或假设-假设）依赖有向边。"""

    src: str = ""
    dst: str = ""
    kind: str = "supports"

    def to_dict(self) -> dict[str, Any]:
        return {"src": self.src, "dst": self.dst, "kind": self.kind}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DependencyEdge":
        return cls(src=_as_str(payload.get("src")),
                   dst=_as_str(payload.get("dst")),
                   kind=_as_str(payload.get("kind")) or "supports")


@dataclass
class ClaimNode:
    """一个待评估论断节点（作为依赖图中的汇点）。"""

    cid: str = ""
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"cid": self.cid, "text": self.text}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ClaimNode":
        return cls(cid=_as_str(payload.get("cid")),
                   text=_as_str(payload.get("text")))


@dataclass
class ContradictionPair:
    """一对相互矛盾的假设及其可解释依据。"""

    a_aid: str = ""
    b_aid: str = ""
    subject: str = ""
    category: str = ""
    polarity_conflict: bool = False
    antonym_hit: bool = False
    antonym_pair: list[str] = field(default_factory=list)
    similarity: float = 0.0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "a_aid": self.a_aid, "b_aid": self.b_aid,
            "subject": self.subject, "category": self.category,
            "polarity_conflict": self.polarity_conflict,
            "antonym_hit": self.antonym_hit,
            "antonym_pair": list(self.antonym_pair),
            "similarity": round6(self.similarity),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContradictionPair":
        return cls(
            a_aid=_as_str(payload.get("a_aid")),
            b_aid=_as_str(payload.get("b_aid")),
            subject=_as_str(payload.get("subject")),
            category=_as_str(payload.get("category")),
            polarity_conflict=_as_bool(payload.get("polarity_conflict")),
            antonym_hit=_as_bool(payload.get("antonym_hit")),
            antonym_pair=[_as_str(x)
                          for x in _as_list(payload.get("antonym_pair"))],
            similarity=_as_float(payload.get("similarity")),
            reason=_as_str(payload.get("reason")),
        )


@dataclass
class SchemaIssue:
    """一条 schema / 一致性校验问题。"""

    path: str = ""
    message: str = ""
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "message": self.message,
                "severity": self.severity}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SchemaIssue":
        return cls(path=_as_str(payload.get("path")),
                   message=_as_str(payload.get("message")),
                   severity=_as_str(payload.get("severity")) or "error")

    def __str__(self) -> str:
        return f"[{self.severity}] {self.path}: {self.message}"


@dataclass
class DependencyGraph:
    """假设-论断依赖有向图及其环/拓扑序/层级。"""

    nodes: list[str] = field(default_factory=list)
    edges: list[DependencyEdge] = field(default_factory=list)
    topological_order: list[str] = field(default_factory=list)
    cycle: list[str] = field(default_factory=list)
    has_cycle: bool = False
    node_count: int = 0
    edge_count: int = 0
    levels: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": list(self.nodes),
            "edges": [e.to_dict() for e in self.edges],
            "topological_order": list(self.topological_order),
            "cycle": list(self.cycle),
            "has_cycle": self.has_cycle,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "levels": dict(self.levels),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DependencyGraph":
        return cls(
            nodes=[_as_str(x) for x in _as_list(payload.get("nodes"))],
            edges=[DependencyEdge.from_dict(e)
                   for e in _as_list(payload.get("edges"))
                   if isinstance(e, Mapping)],
            topological_order=[_as_str(x)
                               for x in _as_list(payload.get("topological_order"))],
            cycle=[_as_str(x) for x in _as_list(payload.get("cycle"))],
            has_cycle=_as_bool(payload.get("has_cycle")),
            node_count=_as_int(payload.get("node_count")),
            edge_count=_as_int(payload.get("edge_count")),
            levels={_as_str(k): _as_int(v)
                    for k, v in _as_dict(payload.get("levels")).items()},
        )


@dataclass
class AnalysisReport:
    """本步完整分析结果的顶层容器（可 JSON 往返）。"""

    main_question: str = ""
    data_origin: str = ""
    notice: str = ""
    generated_at: str = ""
    assumptions: list[Assumption] = field(default_factory=list)
    claims: list[ClaimNode] = field(default_factory=list)
    edges: list[DependencyEdge] = field(default_factory=list)
    documents: list[Document] = field(default_factory=list)
    graph: DependencyGraph = field(default_factory=DependencyGraph)
    contradictions: list[ContradictionPair] = field(default_factory=list)
    issues: list[SchemaIssue] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "main_question": self.main_question,
            "data_origin": self.data_origin,
            "notice": self.notice,
            "generated_at": self.generated_at,
            "assumptions": [a.to_dict() for a in self.assumptions],
            "claims": [c.to_dict() for c in self.claims],
            "edges": [e.to_dict() for e in self.edges],
            "documents": [d.to_dict() for d in self.documents],
            "graph": self.graph.to_dict(),
            "contradictions": [p.to_dict() for p in self.contradictions],
            "issues": [i.to_dict() for i in self.issues],
            "config": dict(self.config),
            "metrics": dict(self.metrics),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AnalysisReport":
        graph_raw = payload.get("graph")
        graph = (DependencyGraph.from_dict(graph_raw)
                 if isinstance(graph_raw, Mapping) else DependencyGraph())
        return cls(
            main_question=_as_str(payload.get("main_question")),
            data_origin=_as_str(payload.get("data_origin")),
            notice=_as_str(payload.get("notice")),
            generated_at=_as_str(payload.get("generated_at")),
            assumptions=[Assumption.from_dict(a)
                         for a in _as_list(payload.get("assumptions"))
                         if isinstance(a, Mapping)],
            claims=[ClaimNode.from_dict(c)
                    for c in _as_list(payload.get("claims"))
                    if isinstance(c, Mapping)],
            edges=[DependencyEdge.from_dict(e)
                   for e in _as_list(payload.get("edges"))
                   if isinstance(e, Mapping)],
            documents=[Document.from_dict(d)
                       for d in _as_list(payload.get("documents"))
                       if isinstance(d, Mapping)],
            graph=graph,
            contradictions=[ContradictionPair.from_dict(p)
                            for p in _as_list(payload.get("contradictions"))
                            if isinstance(p, Mapping)],
            issues=[SchemaIssue.from_dict(i)
                    for i in _as_list(payload.get("issues"))
                    if isinstance(i, Mapping)],
            config=_as_dict(payload.get("config")),
            metrics=_as_dict(payload.get("metrics")),
        )


# ---------------------------------------------------------------------------
# 4. 规则引擎：可解释触发词扫描与显式/隐含区分
# ---------------------------------------------------------------------------


def scan_triggers(text: Any, *, aid: str = "",
                  rules: Sequence[tuple] = TRIGGER_RULES) -> list[RuleHit]:
    """在文本上逐条扫描触发词规则，返回带字符跨度的可解释命中列表。

    同一规则的同一触发词可命中多处；重复跨度去重。若规则表本身不合规
    （方向越界）则抛 RuleEngineError，不静默跳过。
    """
    body = _as_str(text)
    hits: list[RuleHit] = []
    seen: set[tuple[str, int, int]] = set()
    for rule in rules:
        if len(rule) != 6:
            raise RuleEngineError(f"规则条目必须含 6 个字段，实际 {len(rule)}")
        rule_id, direction, category_hint, weight, patterns, explanation = rule
        if direction not in DIRECTIONS:
            raise RuleEngineError(f"规则 {rule_id} 方向 {direction!r} 非法")
        for pattern in patterns:
            for start, end in _find_all_spans(body, pattern):
                key = (rule_id, start, end)
                if key in seen:
                    continue
                seen.add(key)
                hits.append(RuleHit(
                    aid=aid, rule_id=rule_id, direction=direction,
                    category_hint=category_hint, trigger=pattern,
                    matched=body[start:end], span_start=start, span_end=end,
                    weight=float(weight), explanation=explanation,
                ))
    hits.sort(key=lambda h: (h.span_start, h.rule_id, h.trigger))
    return hits


def classify_explicitness(hits: Sequence[RuleHit]) -> tuple[str, float, list[str]]:
    """按隐式/显式权重聚合成显式性级别、置信度与依据规则 id。

    * 隐式线索多于显式线索 -> implicit
    * 显式线索多于隐式线索 -> explicit
    * 两者都出现且权重相当 -> mixed
    * 无线索 -> unspecified（会作为「待核」依据之一）
    """
    implicit_weight = sum(h.weight for h in hits if h.direction == "implicit")
    explicit_weight = sum(h.weight for h in hits if h.direction == "explicit")
    basis = sorted({h.rule_id for h in hits
                    if h.direction in ("implicit", "explicit")})
    total = implicit_weight + explicit_weight
    confidence = round6(clamp(safe_ratio(total, total + 1.0), 0.0, 1.0))
    if implicit_weight > 0 and explicit_weight > 0:
        if abs(implicit_weight - explicit_weight) < 1e-9:
            level = "mixed"
        else:
            level = "implicit" if implicit_weight > explicit_weight else "explicit"
    elif implicit_weight > 0:
        level = "implicit"
    elif explicit_weight > 0:
        level = "explicit"
    else:
        level = "unspecified"
    return level, confidence, basis


def category_from_hits(hits: Sequence[RuleHit], declared: str) -> tuple[str, list[str]]:
    """类别以录入字段为准；未归类时用命中规则的具体类别提示投票补全。

    只采纳 category_hint 不等于 "unclassified" 的规则，避免把通用线索
    误当成类别证据。返回 (类别, 采纳的规则 id 列表)。
    """
    if declared in CATEGORIES and declared != "unclassified":
        return declared, []
    votes: dict[str, int] = {}
    voters: dict[str, list[str]] = {}
    for hit in hits:
        hint = hit.category_hint
        if hint in CATEGORIES and hint != "unclassified":
            votes[hint] = votes.get(hint, 0) + 1
            voters.setdefault(hint, []).append(hit.rule_id)
    if not votes:
        return "unclassified", []
    best = sorted(votes, key=lambda k: (-votes[k], k))[0]
    return best, sorted(set(voters[best]))


def has_untested_signal(assumption: Assumption,
                        hits: Sequence[RuleHit]) -> tuple[bool, list[str]]:
    """判定是否存在「从未被检验」的可解释线索。

    线索来自：录入的 evidence_never_tested 字段，或否定类规则命中，
    或该字段文本同时含否定词与检验动词（如「未做检验」）。
    """
    reasons: list[str] = []
    if assumption.evidence_never_tested:
        reasons.append("录入了从未被检验的证据说明")
        if (NEGATION_RE.search(assumption.evidence_never_tested)
                and TEST_MARKER_RE.search(assumption.evidence_never_tested)):
            reasons.append("证据说明同时包含否定词与检验动词")
    negation_rules = sorted({h.rule_id for h in hits
                             if h.direction == "negation"})
    if negation_rules:
        reasons.append("否定类触发词命中：" + ", ".join(negation_rules))
    return bool(reasons), reasons


# ---------------------------------------------------------------------------
# 5. 来源定位绑定与逐字校验
# ---------------------------------------------------------------------------


def build_corpus(documents: Sequence[Document]) -> list[tuple[str, int, int, str]]:
    """把文档展开为 (doc_id, page, paragraph, text) 语料元组列表。"""
    corpus: list[tuple[str, int, int, str]] = []
    for document in documents:
        for passage in document.passages:
            corpus.append((document.doc_id, passage.page,
                           passage.paragraph, passage.text))
    return corpus


def verbatim_locate(quote: Any,
                    corpus: Sequence[tuple[str, int, int, str]]
                    ) -> tuple[bool, str, int, int, int, str]:
    """在语料中逐字定位引句。

    比较前去掉全部空白字符（中文原文无词间空格，英文忽略排版折行），
    再要求引句作为连续子串精确出现；这是「逐字」校验，不是模糊匹配。
    返回 (found, doc_id, page, paragraph, offset, matched_text)，其中
    offset 是去空白语料串中的字符下标。
    """
    needle = "".join(_as_str(quote).split())
    if not needle:
        return False, "", 0, 0, -1, ""
    for doc_id, page, paragraph, text in corpus:
        haystack = "".join(_as_str(text).split())
        index = haystack.find(needle)
        if index >= 0:
            return True, doc_id, page, paragraph, index, \
                haystack[index:index + len(needle)]
    return False, "", 0, 0, -1, ""


def validate_source_ref(source: SourceRef,
                        documents: Sequence[Document]) -> tuple[bool, int, str, bool, bool]:
    """校验一条来源定位：文档存在、引句逐字命中、页码/段落号可定位。

    返回 (found, offset, matched_text, doc_ok, page_ok)。found 为 False 时
    调用方必须把该假设标为「待核」，不得臆断来源成立。
    """
    if not source.doc_id:
        return False, -1, "", False, False
    matched_docs = [d for d in documents if d.doc_id == source.doc_id]
    if not matched_docs:
        return False, -1, "", False, False
    document = matched_docs[0]
    corpus = [(document.doc_id, p.page, p.paragraph, p.text)
              for p in document.passages]
    found, _doc, _page, _para, offset, matched = verbatim_locate(
        source.quote, corpus)
    page_ok = (source.page == 0 and source.paragraph == 0) or any(
        p.page == source.page and p.paragraph == source.paragraph
        for p in document.passages)
    return found, offset, matched, True, page_ok


# ---------------------------------------------------------------------------
# 6. 假设-论断依赖有向图：环检测、拓扑排序、传递闭包
# ---------------------------------------------------------------------------


def build_adjacency(nodes: Sequence[str],
                    edges: Sequence[DependencyEdge]
                    ) -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    """构造稳定邻接表与入度表。节点按给定顺序去重，邻接按字典序排序。"""
    ordered_nodes = list(dict.fromkeys(_as_str(n) for n in nodes))
    node_set = set(ordered_nodes)
    adjacency: dict[str, list[str]] = {n: [] for n in ordered_nodes}
    in_degree: dict[str, int] = {n: 0 for n in ordered_nodes}
    for edge in edges:
        src, dst = _as_str(edge.src), _as_str(edge.dst)
        if src not in node_set or dst not in node_set:
            raise GraphError(f"依赖边端点不在节点集合内：{src}->{dst}")
        if dst not in adjacency[src]:
            adjacency[src].append(dst)
            in_degree[dst] += 1
    for node in adjacency:
        adjacency[node].sort()
    return ordered_nodes, adjacency, in_degree


def detect_cycle(nodes: Sequence[str],
                 edges: Sequence[DependencyEdge]) -> list[str]:
    """DFS 三色标记检测一条有向环，返回环上的节点序列；无环返回空列表。

    遍历顺序对节点/邻居都排序，保证结果确定可复现。
    """
    ordered_nodes, adjacency, _ = build_adjacency(nodes, edges)
    color: dict[str, int] = {n: 0 for n in ordered_nodes}
    path: list[str] = []
    found: list[str] = []

    def visit(node: str) -> bool:
        color[node] = 1
        path.append(node)
        for neighbor in adjacency[node]:
            state = color.get(neighbor, 0)
            if state == 0:
                if visit(neighbor):
                    return True
            elif state == 1:
                index = path.index(neighbor)
                found.extend(path[index:])
                return True
        path.pop()
        color[node] = 2
        return False

    for start in ordered_nodes:
        if color[start] == 0 and visit(start):
            break
    return found


def topological_sort(nodes: Sequence[str],
                     edges: Sequence[DependencyEdge]) -> tuple[list[str], bool]:
    """Kahn 拓扑排序，用最小堆按节点名字典序取可用节点，保证稳定序。

    返回 (order, ok)；存在环时 ok=False 且 order 仅含已排出的部分节点。
    """
    ordered_nodes, adjacency, in_degree = build_adjacency(nodes, edges)
    heap = [n for n in ordered_nodes if in_degree[n] == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        node = heapq.heappop(heap)
        order.append(node)
        for neighbor in adjacency[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                heapq.heappush(heap, neighbor)
    return order, len(order) == len(ordered_nodes)


def transitive_successors(nodes: Sequence[str],
                          edges: Sequence[DependencyEdge],
                          start: str) -> set[str]:
    """从 start 出发沿有向边可达的全部后继节点（不含 start 自身）。"""
    _ordered, adjacency, _ = build_adjacency(nodes, edges)
    if start not in adjacency:
        return set()
    seen: set[str] = set()
    queue = deque(adjacency[start])
    while queue:
        node = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        queue.extend(adjacency.get(node, []))
    return seen


def downstream_claims(nodes: Sequence[str],
                      edges: Sequence[DependencyEdge],
                      start: str,
                      claim_ids: Iterable[str]) -> set[str]:
    """start 影响的论断集合 = 后继节点与论断集合的交集。"""
    successors = transitive_successors(nodes, edges, start)
    return successors & set(claim_ids)


def graph_levels(nodes: Sequence[str],
                 edges: Sequence[DependencyEdge]) -> dict[str, int]:
    """按拓扑序计算每个节点的最长路径层级；有环时返回空字典。"""
    ordered_nodes, adjacency, _ = build_adjacency(nodes, edges)
    order, ok = topological_sort(ordered_nodes, edges)
    if not ok:
        return {}
    level = {n: 0 for n in ordered_nodes}
    for node in order:
        for neighbor in adjacency[node]:
            if level[neighbor] < level[node] + 1:
                level[neighbor] = level[node] + 1
    return level


def compute_graph(nodes: Sequence[str],
                  edges: Sequence[DependencyEdge]) -> DependencyGraph:
    """把节点与边汇总为一个完整的 DependencyGraph（含环/拓扑序/层级）。"""
    all_nodes = list(dict.fromkeys(
        [_as_str(n) for n in nodes]
        + [_as_str(e.src) for e in edges]
        + [_as_str(e.dst) for e in edges]))
    cycle = detect_cycle(all_nodes, edges)
    order, ok = topological_sort(all_nodes, edges)
    levels = graph_levels(all_nodes, edges) if ok else {}
    return DependencyGraph(
        nodes=all_nodes, edges=list(edges), topological_order=order,
        cycle=cycle, has_cycle=bool(cycle), node_count=len(all_nodes),
        edge_count=len(edges), levels=levels,
    )


# ---------------------------------------------------------------------------
# 7. 可检验性分级、影响范围评估、矛盾对检测、待核判定
# ---------------------------------------------------------------------------


def classify_testability(assumption: Assumption, *, source_ok: bool,
                         config: Mapping[str, Any]
                         ) -> tuple[str, float, list[str]]:
    """按可复算打分把假设映射到可检验性级别。

    打分项（公开口径）：可操作检验建议 +0.50；来源引句逐字命中 +0.20；
    明确记录从未被检验的证据 +0.15；类别可观测（非未归类）+0.15。
    阈值由 config 覆盖：>=direct / >=proxy / >=conditional / 否则当前不可检验。
    """
    score = 0.0
    reasons: list[str] = []
    if assumption.test_proposal.strip():
        score += 0.50
        reasons.append("提供可操作检验建议")
    if source_ok:
        score += 0.20
        reasons.append("来源引句逐字命中")
    if assumption.evidence_never_tested.strip():
        score += 0.15
        reasons.append("明确记录从未被检验的证据")
    if assumption.category in CATEGORIES and assumption.category != "unclassified":
        score += 0.15
        reasons.append("类别可观测")
    score = round6(clamp(score, 0.0, 1.0))
    direct = _as_float(config.get("testability_direct"), DEFAULT_TESTABILITY_DIRECT)
    proxy = _as_float(config.get("testability_proxy"), DEFAULT_TESTABILITY_PROXY)
    conditional = _as_float(config.get("testability_conditional"),
                            DEFAULT_TESTABILITY_CONDITIONAL)
    if score >= direct:
        level = "directly_testable"
    elif score >= proxy:
        level = "proxy_testable"
    elif score >= conditional:
        level = "conditional"
    else:
        level = "untestable_current"
    return level, score, reasons


def assess_impact(aid: str, nodes: Sequence[str],
                  edges: Sequence[DependencyEdge],
                  claim_ids: Iterable[str],
                  config: Mapping[str, Any]
                  ) -> tuple[str, int, int, bool, float, list[str]]:
    """用依赖图传递闭包评估假设的影响范围。

    affected = 该假设可达的论断数；depth = 到受影响论断的最长层级差；
    on_critical = depth>=2（位于较长依赖链上游）。分级阈值可由 config 覆盖。
    """
    affected = downstream_claims(nodes, edges, aid, claim_ids)
    count = len(affected)
    levels = graph_levels(nodes, edges)
    base = levels.get(aid, 0)
    depth = max((levels.get(c, base) - base for c in affected), default=0)
    on_critical = depth >= 2
    broad_min = _as_int(config.get("impact_broad_min"),
                        DEFAULT_IMPACT_BROAD_MIN)
    critical_min = _as_int(config.get("impact_critical_min"),
                           DEFAULT_IMPACT_CRITICAL_MIN)
    reasons = [f"可达论断 {count} 个", f"最长依赖链层级差 {depth}"]
    if on_critical:
        reasons.append("位于较长依赖链上游")
    score = round6(clamp(
        0.40 * min(1.0, safe_ratio(count, max(1, critical_min)))
        + 0.35 * min(1.0, safe_ratio(depth, 2.0))
        + 0.25 * (1.0 if on_critical else 0.0), 0.0, 1.0))
    if count >= critical_min or (count >= broad_min and on_critical):
        level = "critical"
    elif count >= broad_min:
        level = "broad"
    elif count >= 1:
        level = "moderate"
    else:
        level = "local"
    return level, count, depth, on_critical, score, reasons


def detect_contradictions(assumptions: Sequence[Assumption],
                          config: Mapping[str, Any]
                          ) -> list[ContradictionPair]:
    """两两检测相互矛盾的假设对。

    判定条件：同一 subject（非空）+ 极性相反（affirm/negate）+ 同类或
    反义词命中。命中数不足 min_hits 的线索不输出，避免把措辞差异误判矛盾。
    """
    min_hits = _as_int(config.get("contradiction_min_hits"),
                       DEFAULT_CONTRADICTION_MIN_HITS)
    pairs: list[ContradictionPair] = []
    for i, left in enumerate(assumptions):
        for right in assumptions[i + 1:]:
            if not left.subject or left.subject != right.subject:
                continue
            polarity_conflict = (
                {left.polarity, right.polarity} == {"affirm", "negate"})
            antonym_flag, antonym_words = has_antonym(
                left.statement + left.attribute,
                right.statement + right.attribute)
            same_category = left.category == right.category
            hits = sum((polarity_conflict, antonym_flag, same_category))
            if not polarity_conflict or hits < min_hits + 1:
                continue
            if not (same_category or antonym_flag):
                continue
            reason_parts = ["同一主体且极性相反"]
            if same_category:
                reason_parts.append("同类假设")
            if antonym_flag:
                reason_parts.append(
                    "反义词命中 " + "/".join(antonym_words))
            reason_parts.append("需人工裁决，程序不断言谁对")
            pairs.append(ContradictionPair(
                a_aid=left.aid, b_aid=right.aid,
                subject=left.subject, category=left.category,
                polarity_conflict=polarity_conflict,
                antonym_hit=antonym_flag,
                antonym_pair=list(antonym_words),
                similarity=round6(normalized_similarity(
                    left.statement, right.statement)),
                reason="；".join(reason_parts),
            ))
    return pairs


def resolve_status(assumption: Assumption, hits: Sequence[RuleHit], *,
                   source_ok: bool, contradicted_ids: set[str],
                   config: Mapping[str, Any]
                   ) -> tuple[str, list[str], str]:
    """综合判定假设状态；证据不足一律标为「待核」而非臆断。

    优先级：卷入矛盾 -> contradicted（需人工裁决）；否则若缺关键字段、
    来源未逐字命中、或可解释触发词不足 -> pending_review 并写明理由；
    全部满足 -> registered（已登记，可解释，非「已证明」）。
    """
    if assumption.aid in contradicted_ids:
        return "contradicted", ["卷入相互矛盾的假设对，需人工裁决"], ""
    min_hits = _as_int(config.get("min_rule_hits"), DEFAULT_MIN_RULE_HITS)
    reasons: list[str] = []
    if not assumption.accepted_by.strip():
        reasons.append("未注明谁默认接受")
    if not assumption.evidence_never_tested.strip():
        reasons.append("未注明从未被检验的证据")
    if not source_ok:
        reasons.append("来源定位缺失或原文引句未逐字命中，证据不足")
    if len(hits) < min_hits:
        reasons.append("缺少可解释的隐含前提触发词命中")
    if reasons:
        return PENDING_STATUS, reasons, "；".join(reasons)
    return "registered", ["字段齐备、来源逐字命中、触发词可解释"], ""


# ---------------------------------------------------------------------------
# 8. Schema / 一致性校验（返回全部问题，不遇错即停）
# ---------------------------------------------------------------------------


def validate_assumption(assumption: Assumption, *,
                        config: Mapping[str, Any]) -> list[SchemaIssue]:
    """单条假设的完整 schema 校验。"""
    issues: list[SchemaIssue] = []
    path = f"assumptions[{assumption.aid or '?'}]"
    min_statement = _as_int(config.get("min_statement_chars"),
                            DEFAULT_MIN_STATEMENT_CHARS)
    min_quote = _as_int(config.get("min_quote_chars"),
                        DEFAULT_MIN_QUOTE_CHARS)
    if not assumption.aid.strip():
        issues.append(SchemaIssue(f"{path}.aid", "假设编号为空"))
    if len(assumption.statement) < min_statement:
        issues.append(SchemaIssue(
            f"{path}.statement",
            f"假设陈述少于 {min_statement} 字符"))
    if not assumption.accepted_by.strip():
        issues.append(SchemaIssue(f"{path}.accepted_by", "未注明谁默认接受"))
    if not assumption.evidence_never_tested.strip():
        issues.append(SchemaIssue(
            f"{path}.evidence_never_tested", "未注明从未被检验的证据"))
    if assumption.category not in CATEGORIES:
        issues.append(SchemaIssue(f"{path}.category",
                                  f"类别 {assumption.category!r} 不在分类体系"))
    if assumption.explicitness not in EXPLICITNESS_LEVELS:
        issues.append(SchemaIssue(f"{path}.explicitness", "显式性级别非法"))
    if assumption.testability not in TESTABILITY_LEVELS:
        issues.append(SchemaIssue(f"{path}.testability", "可检验性级别非法"))
    if assumption.impact not in IMPACT_LEVELS:
        issues.append(SchemaIssue(f"{path}.impact", "影响级别非法"))
    if assumption.status not in STATUS_LEVELS:
        issues.append(SchemaIssue(f"{path}.status", "状态非法"))
    if assumption.polarity not in POLARITIES:
        issues.append(SchemaIssue(f"{path}.polarity", "极性非法"))
    if assumption.source and assumption.source.quote.strip() \
            and len(assumption.source.quote.strip()) < min_quote:
        issues.append(SchemaIssue(
            f"{path}.source.quote", f"引句少于 {min_quote} 字符", "warning"))
    if assumption.status == PENDING_STATUS and not assumption.pending_reason:
        issues.append(SchemaIssue(
            f"{path}.pending_reason", "标为待核却未写明理由"))
    return issues


def validate_assumption_set(assumptions: Sequence[Assumption], *,
                            config: Mapping[str, Any]) -> list[SchemaIssue]:
    """整份清单的校验：逐条校验 + 编号唯一 + 状态自洽。"""
    issues: list[SchemaIssue] = []
    if not assumptions:
        issues.append(SchemaIssue("assumptions", "假设清单为空"))
    aids = [a.aid for a in assumptions]
    if len(set(aids)) != len(aids):
        issues.append(SchemaIssue("assumptions[].aid", "假设编号重复"))
    for assumption in assumptions:
        issues.extend(validate_assumption(assumption, config=config))
        if assumption.status != PENDING_STATUS \
                and not assumption.source.quote_verified:
            issues.append(SchemaIssue(
                f"assumptions[{assumption.aid}].status",
                "非待核状态却缺少逐字命中的来源", "warning"))
    return issues


def category_distribution(assumptions: Sequence[Assumption]) -> dict[str, int]:
    """按类别统计条数（键为分类体系中的全部类别，未出现者补 0）。"""
    counts = {category: 0 for category in CATEGORIES}
    for assumption in assumptions:
        key = assumption.category if assumption.category in counts \
            else "unclassified"
        counts[key] += 1
    return counts


# ---------------------------------------------------------------------------
# 9. 输入装载（真实模式下缺文件即阻塞）
# ---------------------------------------------------------------------------


def effective_config(ctx: Any) -> dict[str, Any]:
    """汇总本步方法学参数，全部允许被 ctx.config_value() 覆盖。"""
    return {
        "min_statement_chars": int(ctx.config_value(
            "min_statement_chars", DEFAULT_MIN_STATEMENT_CHARS)),
        "min_quote_chars": int(ctx.config_value(
            "min_quote_chars", DEFAULT_MIN_QUOTE_CHARS)),
        "min_rule_hits": int(ctx.config_value(
            "min_rule_hits_for_registered", DEFAULT_MIN_RULE_HITS)),
        "impact_broad_min": int(ctx.config_value(
            "impact_broad_min", DEFAULT_IMPACT_BROAD_MIN)),
        "impact_critical_min": int(ctx.config_value(
            "impact_critical_min", DEFAULT_IMPACT_CRITICAL_MIN)),
        "contradiction_min_hits": int(ctx.config_value(
            "contradiction_min_hits", DEFAULT_CONTRADICTION_MIN_HITS)),
        "testability_direct": float(ctx.config_value(
            "testability_direct", DEFAULT_TESTABILITY_DIRECT)),
        "testability_proxy": float(ctx.config_value(
            "testability_proxy", DEFAULT_TESTABILITY_PROXY)),
        "testability_conditional": float(ctx.config_value(
            "testability_conditional", DEFAULT_TESTABILITY_CONDITIONAL)),
    }


def load_payload(ctx: Any) -> AnalysisReport:
    """读取 023_input.json，完成全部真实分析并返回结构化报告。

    可选读取上游 021/022（存在则纳入数据血缘，缺失不当作失败）。所有
    假设文本、引句、依赖边都来自输入材料；程序只做识别、校验与分级。
    """
    config = effective_config(ctx)
    data = ctx.require_input(INPUT_NAME, kind="json", min_rows=0)
    if not isinstance(data, Mapping):
        raise MissingInputError("023_input.json 顶层必须是对象")
    raw_assumptions = data.get("assumptions")
    if not isinstance(raw_assumptions, (list, tuple)) or not raw_assumptions:
        raise MissingInputError("023_input.json 必须含非空 assumptions 数组")

    documents = [Document.from_dict(d)
                 for d in _as_list(data.get("documents"))
                 if isinstance(d, Mapping)]
    claims = [ClaimNode.from_dict(c)
              for c in _as_list(data.get("claims"))
              if isinstance(c, Mapping)]
    edges = [DependencyEdge.from_dict(e)
             for e in _as_list(data.get("dependency_edges"))
             if isinstance(e, Mapping)]
    assumptions: list[Assumption] = []
    for index, raw in enumerate(raw_assumptions):
        if isinstance(raw, Mapping):
            assumptions.append(Assumption.from_dict(raw))
        else:
            assumptions.append(Assumption(
                aid=f"record_{index + 1}", statement=_as_str(raw)))

    upstream_used: list[int] = []
    for num in (21, 22):
        if ctx.upstream(num, optional=True) is not None:
            upstream_used.append(num)

    # 未提供显式边时，从假设自身的 depends_on/supports 字段构造（不臆造边）。
    if not edges:
        for assumption in assumptions:
            for dep in assumption.depends_on:
                edges.append(DependencyEdge(assumption.aid, dep, "depends_on"))
            for target in assumption.supports:
                edges.append(DependencyEdge(assumption.aid, target, "supports"))

    # 逐条：触发词扫描 + 类别补全 + 显式性 + 来源逐字校验。
    for assumption in assumptions:
        scan_text = " ".join([
            assumption.statement, assumption.accepted_by,
            assumption.evidence_never_tested, assumption.test_proposal,
            assumption.source.quote if assumption.source else "",
        ])
        assumption.rule_hits = scan_triggers(scan_text, aid=assumption.aid)
        category, category_voters = category_from_hits(
            assumption.rule_hits, assumption.category)
        assumption.category = category
        level, _confidence, basis = classify_explicitness(assumption.rule_hits)
        assumption.explicitness = level
        if category_voters:
            assumption.explanation = (
                "类别由触发规则补全：" + ", ".join(category_voters)
                + "；显式性依据：" + ", ".join(basis))
        else:
            assumption.explanation = (
                "显式性依据：" + (", ".join(basis) or "无可解释触发词命中"))
        found, offset, matched, doc_ok, page_ok = validate_source_ref(
            assumption.source, documents)
        assumption.source.quote_verified = found
        assumption.source.located_offset = offset
        assumption.source.matched_text = matched
        assumption.source.source_kind = "document" if doc_ok else "unbound"
        if doc_ok and not page_ok:
            assumption.source.source_kind = "page_mismatch"

    nodes = [a.aid for a in assumptions] + [c.cid for c in claims]
    graph = compute_graph(nodes, edges)
    claim_ids = {c.cid for c in claims}

    for assumption in assumptions:
        t_level, t_score, _t_reasons = classify_testability(
            assumption, source_ok=assumption.source.quote_verified,
            config=config)
        assumption.testability = t_level
        assumption.testability_score = t_score
        i_level, count, _depth, critical, i_score, _i_reasons = assess_impact(
            assumption.aid, graph.nodes, graph.edges, claim_ids, config)
        assumption.impact = i_level
        assumption.impact_score = i_score
        assumption.downstream_count = count
        assumption.on_critical_path = critical

    contradictions = detect_contradictions(assumptions, config)
    contradicted_ids: set[str] = set()
    for pair in contradictions:
        contradicted_ids.add(pair.a_aid)
        contradicted_ids.add(pair.b_aid)
    for assumption in assumptions:
        status, _reasons, pending_reason = resolve_status(
            assumption, assumption.rule_hits,
            source_ok=assumption.source.quote_verified,
            contradicted_ids=contradicted_ids, config=config)
        assumption.status = status
        assumption.pending_reason = pending_reason

    issues = validate_assumption_set(assumptions, config=config)
    status_counts: dict[str, int] = {s: 0 for s in STATUS_LEVELS}
    for assumption in assumptions:
        status_counts[assumption.status] = status_counts.get(
            assumption.status, 0) + 1
    metrics = {
        "assumption_count": len(assumptions),
        "claim_count": len(claims),
        "document_count": len(documents),
        "edge_count": len(graph.edges),
        "node_count": graph.node_count,
        "has_cycle": graph.has_cycle,
        "cycle_size": len(graph.cycle),
        "contradiction_count": len(contradictions),
        "pending_count": status_counts.get(PENDING_STATUS, 0),
        "registered_count": status_counts.get("registered", 0),
        "contradicted_count": status_counts.get("contradicted", 0),
        "quote_verified_count": sum(
            1 for a in assumptions if a.source.quote_verified),
        "rule_hit_total": sum(len(a.rule_hits) for a in assumptions),
        "upstream_steps_used": list(upstream_used),
        "category_distribution": category_distribution(assumptions),
    }
    origin = "SYNTHETIC_SELFTEST" if ctx.is_selftest else "RESEARCHER_INPUT"
    return AnalysisReport(
        main_question=normalize_whitespace(data.get("main_question")),
        data_origin=origin,
        notice=normalize_whitespace(data.get("notice")) or SELFTEST_NOTICE,
        generated_at=io.utc_now_iso(),
        assumptions=assumptions, claims=claims, edges=graph.edges,
        documents=documents, graph=graph, contradictions=contradictions,
        issues=issues, config=dict(config), metrics=metrics,
    )


# ---------------------------------------------------------------------------
# 10. 产物渲染（只渲染真实字段，不生成结论性文字）
# ---------------------------------------------------------------------------


def render_assumption_rows(report: AnalysisReport) -> list[dict[str, Any]]:
    """把假设清单渲染为 CSV 行（每行对应一条假设）。"""
    rows: list[dict[str, Any]] = []
    for assumption in report.assumptions:
        rows.append({
            "aid": assumption.aid,
            "statement": assumption.statement,
            "accepted_by": assumption.accepted_by,
            "evidence_never_tested": assumption.evidence_never_tested,
            "related_to_main": assumption.related_to_main,
            "category": assumption.category,
            "explicitness": assumption.explicitness,
            "testability": assumption.testability,
            "impact": assumption.impact,
            "status": assumption.status,
            "polarity": assumption.polarity,
            "subject": assumption.subject,
            "doc_id": assumption.source.doc_id,
            "page": assumption.source.page,
            "paragraph": assumption.source.paragraph,
            "quote_verified": assumption.source.quote_verified,
            "located_offset": assumption.source.located_offset,
            "rule_hit_count": len(assumption.rule_hits),
            "downstream_count": assumption.downstream_count,
            "impact_score": round6(assumption.impact_score),
            "testability_score": round6(assumption.testability_score),
            "pending_reason": assumption.pending_reason,
        })
    return rows


def render_rule_hit_rows(report: AnalysisReport) -> list[dict[str, Any]]:
    """把全部触发词命中渲染为 CSV 行（可解释性明细）。"""
    rows: list[dict[str, Any]] = []
    for assumption in report.assumptions:
        for hit in assumption.rule_hits:
            rows.append({
                "aid": hit.aid, "rule_id": hit.rule_id,
                "direction": hit.direction,
                "category_hint": hit.category_hint,
                "trigger": hit.trigger, "matched": hit.matched,
                "span_start": hit.span_start, "span_end": hit.span_end,
                "weight": hit.weight, "explanation": hit.explanation,
            })
    return rows


def render_graph_payload(graph: DependencyGraph) -> dict[str, Any]:
    """把依赖图渲染为结构化 JSON 负载。"""
    payload = graph.to_dict()
    payload["traversal_note"] = (
        "拓扑序由 Kahn 算法按节点名字典序稳定生成；环由 DFS 三色标记检测")
    return payload


def render_contradiction_payload(report: AnalysisReport) -> dict[str, Any]:
    """把矛盾对与口径声明渲染为结构化 JSON 负载。"""
    return {
        "count": len(report.contradictions),
        "pairs": [p.to_dict() for p in report.contradictions],
        "statement": "矛盾对由可解释规则检测，程序不断言哪一方成立，需人工裁决",
    }


def render_verification_payload(report: AnalysisReport,
                                origins: Sequence[Mapping[str, Any]]
                                ) -> dict[str, Any]:
    """把算法清单、参数、口径与数据血缘渲染为核验记录。"""
    algorithms = [
        "scan_triggers: 可解释触发词规则引擎",
        "classify_explicitness: 显式/隐含区分",
        "verbatim_locate: 来源引句逐字校验",
        "detect_cycle / topological_sort: 依赖图环检测与稳定拓扑序",
        "transitive_successors / downstream_claims: 影响范围传递闭包",
        "classify_testability / assess_impact: 可检验性与影响分级",
        "detect_contradictions: 相互矛盾假设对检测",
        "resolve_status: 证据不足标为待核",
        "validate_assumption_set: schema 与状态自洽校验",
    ]
    return {
        "step": STEP_NUM,
        "slug": SLUG,
        "spec_duty": spec_of(STEP_NUM).duty,
        "spec_acceptance": spec_of(STEP_NUM).acceptance,
        "algorithms": algorithms,
        "config": dict(report.config),
        "metrics": dict(report.metrics),
        "schema_issues": [i.to_dict() for i in report.issues],
        "data_origins": [dict(o) for o in origins],
        "statement": (
            "标识符与引句只做本地逐字校验，不等于文献已核实；"
            "状态为 registered 仅表示字段齐备、来源逐字命中且触发词可解释，"
            "程序不代替研究者判定假设是否成立；相关性来自录入字段"),
    }


def impact_percentile_rows(report: AnalysisReport) -> list[tuple[str, float]]:
    """计算影响分数的若干分位数，用于报告中的相对位置说明。"""
    scores = [a.impact_score for a in report.assumptions]
    rows: list[tuple[str, float]] = []
    for q in (0.0, 0.25, 0.5, 0.75, 1.0):
        rows.append((f"{q:.2f}", linear_percentile(scores, q)))
    return rows


def render_markdown(report: AnalysisReport) -> str:
    """渲染主产物 Markdown：完整、可复核、不含结论性文字。"""
    lines: list[str] = []
    lines.append(f"# 步骤 {STEP_NUM:03d} · 隐含假设清单与影响分析")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{report.generated_at}")
    lines.append(f"- 数据来源：{report.data_origin}")
    lines.append(f"- 数据声明：{report.notice}")
    lines.append(f"- 主问题：{report.main_question or '（未提供）'}")
    lines.append(f"- 假设条数：{len(report.assumptions)}；"
                 f"论断节点：{len(report.claims)}；"
                 f"语料文档：{len(report.documents)}")
    lines.append("")
    lines.append("> 本文件由程序依据录入的假设条目、原文引句与依赖边结构化生成。"
                 "程序不代写假设内容、不臆断证据不足的条目、不代替人工判读；"
                 "「谁默认接受」「从未被检验的证据」「与主问题相关」三列为验收核心。")
    lines.append("")
    lines.append("## 1. 分类体系与枚举口径")
    lines.append("")
    lines.append(io.markdown_table(
        ["类别键", "含义"],
        [[key, CATEGORY_LABELS.get(key, "")] for key in CATEGORIES],
    ))
    lines.append("## 2. 方法学参数（可被 config 覆盖）")
    lines.append("")
    lines.append(io.markdown_table(
        ["参数", "取值"],
        [[key, str(value)] for key, value in sorted(report.config.items())],
    ))
    lines.append("## 3. 假设清单（逐条）")
    lines.append("")
    for index, assumption in enumerate(report.assumptions, 1):
        lines.append(f"### 3.{index} {assumption.aid} · {assumption.statement}")
        lines.append("")
        lines.append(f"- 谁默认接受：{assumption.accepted_by or '（未注明）'}")
        lines.append(f"- 从未被检验的证据："
                     f"{assumption.evidence_never_tested or '（未注明）'}")
        lines.append(f"- 与主问题相关：{'是' if assumption.related_to_main else '否'}"
                     "（来自录入字段，程序不代为判定）")
        lines.append(f"- 类别：`{assumption.category}`／"
                     f"显式性：`{assumption.explicitness}`／"
                     f"极性：`{assumption.polarity}`")
        lines.append(f"- 可检验性：`{assumption.testability}`"
                     f"（打分 {assumption.testability_score:.4f}）／"
                     f"影响范围：`{assumption.impact}`"
                     f"（打分 {assumption.impact_score:.4f}，"
                     f"可达论断 {assumption.downstream_count} 个）")
        lines.append(f"- 状态：`{assumption.status}`"
                     f"{'【' + PENDING_LABEL + '】' if assumption.status == PENDING_STATUS else ''}")
        if assumption.pending_reason:
            lines.append(f"- 待核理由：{assumption.pending_reason}")
        if assumption.test_proposal:
            lines.append(f"- 可操作检验建议：{assumption.test_proposal}")
        source = assumption.source
        lines.append(f"- 来源定位：doc_id={source.doc_id or '（缺）'}，"
                     f"page={source.page}，paragraph={source.paragraph}，"
                     f"kind={source.source_kind}")
        lines.append(f"- 原文引句：{source.quote or '（缺）'}")
        lines.append(f"- 逐字校验：quote_verified="
                     f"{'是' if source.quote_verified else '否'}，"
                     f"offset={source.located_offset}，"
                     f"matched={source.matched_text or '（无）'}")
        lines.append(f"- 识别依据：{assumption.explanation}")
        if assumption.rule_hits:
            lines.append("- 触发词命中：")
            lines.append("")
            lines.append(io.markdown_table(
                ["规则", "方向", "命中词", "跨度", "解释"],
                [[h.rule_id, h.direction, h.matched,
                  f"{h.span_start}-{h.span_end}", h.explanation]
                 for h in assumption.rule_hits],
            ))
        lines.append("")
    lines.append("## 4. 来源定位与逐字校验汇总")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "文档", "页/段", "引句", "逐字命中", "偏移量"],
        [[a.aid, a.source.doc_id or "（缺）",
          f"{a.source.page}/{a.source.paragraph}",
          a.source.quote or "（缺）",
          "是" if a.source.quote_verified else "否",
          a.source.located_offset]
         for a in report.assumptions],
    ))
    lines.append("> 逐字校验口径：去除全部空白后，引句必须作为连续子串精确出现在"
                 "给定文档的段落原文中；未命中者状态标为「待核」。")
    lines.append("")
    lines.append("## 5. 假设-论断依赖有向图")
    lines.append("")
    graph = report.graph
    lines.append(f"- 节点数：{graph.node_count}；边数：{graph.edge_count}；"
                 f"是否有环：{'是' if graph.has_cycle else '否'}")
    if graph.cycle:
        lines.append(f"- 检测到的环：{' -> '.join(graph.cycle)}")
    else:
        lines.append("- 环检测：未检测到有向环（DFS 三色标记）")
    lines.append(f"- 拓扑序（Kahn，字典序稳定）："
                 f"{' -> '.join(graph.topological_order) or '（空）'}")
    lines.append("")
    lines.append(io.markdown_table(
        ["起点", "终点", "边类型"],
        [[e.src, e.dst, e.kind] for e in graph.edges],
    ))
    if graph.levels:
        lines.append(io.markdown_table(
            ["节点", "最长路径层级"],
            [[node, str(level)]
             for node, level in sorted(graph.levels.items())],
        ))
    lines.append("## 6. 可检验性与影响范围矩阵")
    lines.append("")
    lines.append(io.markdown_table(
        ["编号", "可检验性", "检验打分", "影响范围", "影响打分",
         "可达论断数", "关键链", "状态"],
        [[a.aid, a.testability, f"{a.testability_score:.4f}",
          a.impact, f"{a.impact_score:.4f}", a.downstream_count,
          "是" if a.on_critical_path else "否", a.status]
         for a in report.assumptions],
    ))
    lines.append("影响分数分位数（供相对位置参考，非研究判定）：")
    lines.append("")
    lines.append(io.markdown_table(
        ["分位", "影响分数"],
        [[label, f"{value:.4f}"]
         for label, value in impact_percentile_rows(report)],
    ))
    lines.append("## 7. 相互矛盾的假设对")
    lines.append("")
    if report.contradictions:
        lines.append(io.markdown_table(
            ["假设甲", "假设乙", "主体", "类别", "极性冲突",
             "反义命中", "相似度", "依据"],
            [[p.a_aid, p.b_aid, p.subject, p.category,
              "是" if p.polarity_conflict else "否",
              "是" if p.antonym_hit else "否",
              f"{p.similarity:.4f}", p.reason]
             for p in report.contradictions],
        ))
    else:
        lines.append("未检测到满足条件的相互矛盾假设对。")
    lines.append("")
    lines.append("## 8. 待核清单（证据不足，非臆断）")
    lines.append("")
    pending = [a for a in report.assumptions
               if a.status == PENDING_STATUS]
    if pending:
        lines.append(io.markdown_table(
            ["编号", "假设陈述", "待核理由"],
            [[a.aid, a.statement, a.pending_reason] for a in pending],
        ))
    else:
        lines.append("无待核条目。")
    lines.append("")
    lines.append("## 9. 显式/隐含区分说明")
    lines.append("")
    lines.append("显式性由规则引擎对「默认/隐含/惯例/显然」等隐式线索与"
                 "「明确假设/显式声明」等显式线索的加权聚合得到；"
                 "两者都出现且权重相当记为 mixed，无线索记为 unspecified，"
                 "后者会触发「待核」判定。触发词逐条列于第 3 节，可复核。")
    lines.append("")
    lines.append("## 10. 验收标准与程序化断言口径")
    lines.append("")
    lines.append(f"> 原始验收标准：{spec_of(STEP_NUM).acceptance}")
    lines.append("")
    lines.append("验收断言逐条在 acceptance() 中基于本产物与结构化 JSON/CSV "
                 "的真实内容重新计算，覆盖：谁默认接受、从未被检验的证据、"
                 "与主问题相关、分类体系、逐字校验绑定、依赖图无环、"
                 "拓扑序覆盖全部节点、矛盾对一致性、CSV 行数、JSON 往返、"
                 "待核均有理由、内嵌自测全通过、报告含全部假设与数据血缘。")
    lines.append("")
    lines.append("## 11. 口径与限制")
    lines.append("")
    lines.append("- 自检（selftest）模式使用明确标注 SYNTHETIC 的合成材料，"
                 "其产物不是科研证据，仅用于验证代码路径真实可执行。")
    lines.append("- 真实（real）模式要求 inputs/ 中由研究者录入的材料；"
                 "缺输入时步骤被阻塞，程序不生成任何替代内容。")
    lines.append("- 程序只能把进度账本推进到「待验证」；「已完成」须人工确认。")
    lines.append("- 规则命中、可检验性、影响分级、矛盾对均为可解释的计算结果，"
                 "不代替研究者对假设是否成立作出判定。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 11. 内嵌确定性自测：不依赖外部文件或网络
# ---------------------------------------------------------------------------


def _case(name: str, actual: Any, expected: Any, *,
          tolerance: float = 0.0) -> dict[str, Any]:
    """构造一条确定性用例；数值型可给容差。"""
    if tolerance > 0 and isinstance(actual, (int, float)) \
            and isinstance(expected, (int, float)):
        passed = abs(float(actual) - float(expected)) <= tolerance
    else:
        passed = actual == expected
    return {"name": name, "passed": bool(passed),
            "actual": actual, "expected": expected}


def self_test() -> list[dict[str, Any]]:
    """≥40 个确定性用例，覆盖全部关键函数与已知参考值。

    自测完全在本文件内联构造样本，不读取任何外部文件、不联网、不依赖
    research_agent 运行上下文；因此可随模块被任意导入后独立调用。
    """
    cases: list[dict[str, Any]] = []

    # --- 规格与常量 ---
    cases.append(_case("spec_slug_matches", spec_of(STEP_NUM).slug, SLUG))
    cases.append(_case("spec_artifact_matches",
                       spec_of(STEP_NUM).artifact_rel, ARTIFACT_MD))
    cases.append(_case("categories_unique",
                       len(set(CATEGORIES)), len(CATEGORIES)))
    cases.append(_case("trigger_rules_well_formed",
                       all(len(r) == 6 and r[1] in DIRECTIONS
                           for r in TRIGGER_RULES), True))

    # --- 文本工具 ---
    cases.append(_case("normalize_whitespace",
                       normalize_whitespace("a  b\tc\nd"), "a b c d"))
    cases.append(_case("fold_unicode_fullwidth",
                       fold_unicode("ＡＢＣ"), "abc"))
    cases.append(_case("tokenize_cjk", tokenize("分布一致"),
                       ["分", "布", "一", "致"]))
    cases.append(_case("tokenize_latin", tokenize("distribution shift"),
                       ["distribution", "shift"]))
    cases.append(_case("token_jaccard_identical",
                       token_jaccard("a b c", "a b c"), 1.0))
    cases.append(_case("token_jaccard_disjoint",
                       token_jaccard("a b", "c d"), 0.0))
    cases.append(_case("levenshtein_kitten",
                       levenshtein("kitten", "sitting"), 3))
    cases.append(_case("levenshtein_empty",
                       levenshtein("", "abc"), 3))
    cases.append(_case("normalized_similarity_known",
                       normalized_similarity("kitten", "sitting"),
                       1.0 - 3.0 / 7.0, tolerance=1e-12))
    cases.append(_case("clamp_upper", clamp(1.7, 0.0, 1.0), 1.0))
    cases.append(_case("clamp_lower", clamp(-2.0, 0.0, 1.0), 0.0))
    cases.append(_case("safe_ratio_normal", safe_ratio(1, 4), 0.25))
    cases.append(_case("safe_ratio_zero", safe_ratio(3, 0), 0.0))
    cases.append(_case("round6_value", round6(0.123456789), 0.123457))
    cases.append(_case("linear_percentile_median",
                       linear_percentile([1, 2, 3, 4], 0.5), 2.5))
    cases.append(_case("linear_percentile_quarter",
                       linear_percentile([10, 20, 30, 40], 0.25), 17.5))
    cases.append(_case("linear_percentile_single",
                       linear_percentile([7], 0.9), 7.0))
    percentile_bad = False
    try:
        linear_percentile([1, 2], 1.5)
    except ValueError:
        percentile_bad = True
    cases.append(_case("linear_percentile_bad_q_raises",
                       percentile_bad, True))

    # --- 规则引擎 ---
    hits_default = scan_triggers("默认假设分布一致", aid="x")
    cases.append(_case("trigger_default_hit",
                       any(h.rule_id == "R_IMP_DEFAULT" for h in hits_default),
                       True))
    cases.append(_case("trigger_assume_hit",
                       any(h.rule_id == "R_IMP_ASSUME" for h in hits_default),
                       True))
    hits_explicit = scan_triggers("明确假设 X 成立", aid="x")
    cases.append(_case("trigger_explicit_hit",
                       any(h.direction == "explicit" for h in hits_explicit),
                       True))
    hits_neg = scan_triggers("未做分布漂移检验", aid="x")
    cases.append(_case("trigger_negation_hit",
                       any(h.direction == "negation" for h in hits_neg),
                       True))
    cases.append(_case("trigger_span_valid",
                       all(h.matched in "默认假设分布一致"
                           for h in hits_default), True))
    cases.append(_case("trigger_sorted_by_span",
                       [h.span_start for h in hits_default]
                       == sorted(h.span_start for h in hits_default), True))
    cases.append(_case("trigger_empty_text",
                       scan_triggers(""), []))

    imp_hit = RuleHit(rule_id="R1", direction="implicit", weight=1.0)
    exp_hit = RuleHit(rule_id="R2", direction="explicit", weight=1.0)
    cases.append(_case("explicitness_implicit",
                       classify_explicitness([imp_hit])[0], "implicit"))
    cases.append(_case("explicitness_explicit",
                       classify_explicitness([exp_hit])[0], "explicit"))
    cases.append(_case("explicitness_mixed",
                       classify_explicitness([imp_hit, exp_hit])[0], "mixed"))
    cases.append(_case("explicitness_unspecified",
                       classify_explicitness([])[0], "unspecified"))
    cases.append(_case("explicitness_confidence_bounded",
                       0.0 <= classify_explicitness([imp_hit])[1] <= 1.0,
                       True))

    cases.append(_case("category_declared_kept",
                       category_from_hits([], "temporal")[0], "temporal"))
    iid_hit = RuleHit(rule_id="R_IMP_IID", direction="implicit",
                      category_hint="independence")
    cases.append(_case("category_voted_from_hits",
                       category_from_hits([iid_hit], "unclassified")[0],
                       "independence"))
    cases.append(_case("category_fallback_unclassified",
                       category_from_hits([], "unclassified")[0],
                       "unclassified"))

    untested = Assumption(aid="u", statement="x",
                          evidence_never_tested="未做检验")
    cases.append(_case("untested_signal_true",
                       has_untested_signal(untested, hits_neg)[0], True))
    blank = Assumption(aid="b", statement="x")
    cases.append(_case("untested_signal_false",
                       has_untested_signal(blank, [])[0], False))

    # --- 反义词与逐字校验 ---
    cases.append(_case("antonym_true",
                       has_antonym("样本相互独立", "样本存在相关")[0], True))
    cases.append(_case("antonym_false",
                       has_antonym("样本相互独立", "样本相互独立")[0], False))
    corpus = [("D1", 3, 2, "我们默认假设训练分布与部署分布一致")]
    cases.append(_case("verbatim_hit",
                       verbatim_locate("我们默认假设", corpus)[0], True))
    cases.append(_case("verbatim_hit_offset",
                       verbatim_locate("我们默认假设", corpus)[4], 0))
    cases.append(_case("verbatim_hit_doc",
                       verbatim_locate("我们默认假设", corpus)[1], "D1"))
    ws_corpus = [("D1", 1, 1, "我们 默认 假设")]
    cases.append(_case("verbatim_whitespace_fold",
                       verbatim_locate("我们默认假设", ws_corpus)[0], True))
    cases.append(_case("verbatim_miss",
                       verbatim_locate("完全不存在的引句", corpus)[0], False))
    cases.append(_case("verbatim_empty_quote",
                       verbatim_locate("", corpus)[0], False))
    document = Document.from_dict({
        "doc_id": "D1", "title": "t",
        "passages": [{"page": 3, "paragraph": 2,
                      "text": "我们默认假设训练分布与部署分布一致"}],
    })
    source = SourceRef.from_dict({
        "doc_id": "D1", "page": 3, "paragraph": 2,
        "quote": "我们默认假设",
    })
    cases.append(_case("validate_source_hit",
                       validate_source_ref(source, [document])[0], True))
    cases.append(_case("validate_source_page_ok",
                       validate_source_ref(source, [document])[4], True))
    missing_doc = SourceRef(doc_id="NOPE", quote="x")
    cases.append(_case("validate_source_missing_doc",
                       validate_source_ref(missing_doc, [document])[3], False))
    cases.append(_case("build_corpus_count",
                       len(build_corpus([document])), 1))

    # --- 图算法（已知参考值） ---
    dag_nodes = ["A", "B", "C", "D"]
    dag_edges = [DependencyEdge("A", "B"), DependencyEdge("A", "C"),
                 DependencyEdge("B", "D"), DependencyEdge("C", "D")]
    cases.append(_case("cycle_dag_none",
                       detect_cycle(dag_nodes, dag_edges), []))
    cases.append(_case("topo_known_order",
                       topological_sort(dag_nodes, dag_edges)[0],
                       ["A", "B", "C", "D"]))
    cases.append(_case("topo_known_ok",
                       topological_sort(dag_nodes, dag_edges)[1], True))
    cases.append(_case("topo_known_len",
                       len(topological_sort(dag_nodes, dag_edges)[0]), 4))
    cases.append(_case("transitive_successors_known",
                       transitive_successors(dag_nodes, dag_edges, "A"),
                       {"B", "C", "D"}))
    cases.append(_case("downstream_claims_known",
                       downstream_claims(dag_nodes, dag_edges, "A", {"D"}),
                       {"D"}))
    cases.append(_case("graph_levels_known",
                       graph_levels(dag_nodes, dag_edges),
                       {"A": 0, "B": 1, "C": 1, "D": 2}))
    ring_nodes = ["A", "B", "C"]
    ring_edges = [DependencyEdge("A", "B"), DependencyEdge("B", "C"),
                  DependencyEdge("C", "A")]
    cases.append(_case("cycle_ring_detected",
                       set(detect_cycle(ring_nodes, ring_edges)),
                       {"A", "B", "C"}))
    cases.append(_case("cycle_ring_length",
                       len(detect_cycle(ring_nodes, ring_edges)), 3))
    cases.append(_case("topo_cycle_ok_false",
                       topological_sort(ring_nodes, ring_edges)[1], False))
    dag_graph = compute_graph(dag_nodes, dag_edges)
    cases.append(_case("compute_graph_node_count",
                       dag_graph.node_count, 4))
    cases.append(_case("compute_graph_edge_count",
                       dag_graph.edge_count, 4))
    cases.append(_case("compute_graph_no_cycle",
                       dag_graph.has_cycle, False))
    cases.append(_case("compute_graph_order_len",
                       len(dag_graph.topological_order), 4))
    graph_bad_edge = False
    try:
        build_adjacency(["A"], [DependencyEdge("A", "Z")])
    except GraphError:
        graph_bad_edge = True
    cases.append(_case("graph_bad_edge_raises", graph_bad_edge, True))

    # --- 分级 / 影响 / 矛盾 / 状态 ---
    test_config = {
        "min_rule_hits": 1, "impact_broad_min": 2, "impact_critical_min": 4,
        "contradiction_min_hits": 1,
        "testability_direct": 0.80, "testability_proxy": 0.50,
        "testability_conditional": 0.25,
    }
    direct = Assumption(aid="t1", statement="x", category="distributional",
                        test_proposal="做检验", evidence_never_tested="未做")
    cases.append(_case("testability_direct",
                       classify_testability(direct, source_ok=True,
                                            config=test_config)[0],
                       "directly_testable"))
    conditional = Assumption(aid="t2", statement="x",
                             category="distributional",
                             evidence_never_tested="未做")
    cases.append(_case("testability_conditional",
                       classify_testability(conditional, source_ok=False,
                                            config=test_config)[0],
                       "conditional"))
    bare = Assumption(aid="t3", statement="x")
    cases.append(_case("testability_untestable",
                       classify_testability(bare, source_ok=False,
                                            config=test_config)[0],
                       "untestable_current"))
    impact_nodes = ["X", "c1", "c2"]
    impact_edges = [DependencyEdge("X", "c1"), DependencyEdge("X", "c2")]
    cases.append(_case("assess_impact_broad",
                       assess_impact("X", impact_nodes, impact_edges,
                                     {"c1", "c2"}, test_config)[0],
                       "broad"))
    cases.append(_case("assess_impact_local",
                       assess_impact("Q", impact_nodes, impact_edges,
                                     {"c1", "c2"}, test_config)[0],
                       "local"))

    left = Assumption(aid="a04", statement="样本之间相互独立",
                      category="independence", polarity="affirm",
                      subject="样本关系", attribute="独立性")
    right = Assumption(aid="a05", statement="样本之间存在相关",
                       category="independence", polarity="negate",
                       subject="样本关系", attribute="相关性")
    cases.append(_case("contradictions_detected",
                       len(detect_contradictions([left, right], test_config)),
                       1))
    cases.append(_case("contradictions_no_false_positive",
                       len(detect_contradictions([left, left], test_config)),
                       0))
    pair = detect_contradictions([left, right], test_config)[0]
    cases.append(_case("contradiction_antonym_hit",
                       pair.antonym_hit, True))
    cases.append(_case("contradiction_subject",
                       pair.subject, "样本关系"))

    complete = Assumption(
        aid="ok", statement="分布一致", accepted_by="领域惯例",
        evidence_never_tested="未做检验", category="distributional",
        status="registered", rule_hits=[imp_hit],
        source=SourceRef(quote_verified=True))
    cases.append(_case("status_registered",
                       resolve_status(complete, [imp_hit], source_ok=True,
                                      contradicted_ids=set(),
                                      config=test_config)[0],
                       "registered"))
    incomplete = Assumption(
        aid="no", statement="分布一致", accepted_by="",
        evidence_never_tested="", source=SourceRef())
    p_status, _p_reasons, p_reason = resolve_status(
        incomplete, [], source_ok=False, contradicted_ids=set(),
        config=test_config)
    cases.append(_case("status_pending", p_status, PENDING_STATUS))
    cases.append(_case("status_pending_reason_nonempty",
                       bool(p_reason), True))
    cases.append(_case("status_contradicted",
                       resolve_status(complete, [imp_hit], source_ok=True,
                                      contradicted_ids={"ok"},
                                      config=test_config)[0],
                       "contradicted"))

    # --- schema 校验 ---
    cases.append(_case("validate_assumption_ok",
                       len(validate_assumption(complete, config=test_config)),
                       0))
    cases.append(_case("validate_assumption_missing",
                       len(validate_assumption(incomplete,
                                              config=test_config)) >= 2,
                       True))
    cases.append(_case("validate_set_empty",
                       len(validate_assumption_set([], config=test_config)),
                       1))
    cases.append(_case("category_distribution_sum",
                       sum(category_distribution([complete, left, right]).values()),
                       3))

    # --- dataclass 往返 ---
    cases.append(_case("roundtrip_passage",
                       Passage.from_dict(Passage(2, 3, "t").to_dict()).to_dict(),
                       Passage(2, 3, "t").to_dict()))
    cases.append(_case("roundtrip_document",
                       Document.from_dict(document.to_dict()).to_dict(),
                       document.to_dict()))
    cases.append(_case("roundtrip_source_ref",
                       SourceRef.from_dict(source.to_dict()).to_dict(),
                       source.to_dict()))
    cases.append(_case("roundtrip_rule_hit",
                       RuleHit.from_dict(imp_hit.to_dict()).to_dict(),
                       imp_hit.to_dict()))
    cases.append(_case("roundtrip_assumption",
                       Assumption.from_dict(complete.to_dict()).to_dict(),
                       complete.to_dict()))
    cases.append(_case("roundtrip_edge",
                       DependencyEdge.from_dict(
                           DependencyEdge("A", "B", "supports").to_dict()
                       ).to_dict(),
                       DependencyEdge("A", "B", "supports").to_dict()))
    cases.append(_case("roundtrip_claim",
                       ClaimNode.from_dict(
                           ClaimNode("c1", "t").to_dict()).to_dict(),
                       ClaimNode("c1", "t").to_dict()))
    cases.append(_case("roundtrip_contradiction",
                       ContradictionPair.from_dict(pair.to_dict()).to_dict(),
                       pair.to_dict()))
    cases.append(_case("roundtrip_schema_issue",
                       SchemaIssue.from_dict(
                           SchemaIssue("p", "m", "warning").to_dict()
                       ).to_dict(),
                       SchemaIssue("p", "m", "warning").to_dict()))
    cases.append(_case("roundtrip_graph",
                       DependencyGraph.from_dict(
                           dag_graph.to_dict()).to_dict(),
                       dag_graph.to_dict()))
    mini_report = AnalysisReport(
        main_question="q", data_origin="SYNTHETIC_SELFTEST",
        notice=SELFTEST_NOTICE, generated_at="2026-01-01T00:00:00+00:00",
        assumptions=[complete], claims=[ClaimNode("c1", "t")],
        edges=[DependencyEdge("ok", "c1")], documents=[document],
        graph=dag_graph, contradictions=[pair],
        issues=[SchemaIssue("p", "m")],
        config={"min_rule_hits": 1}, metrics={"assumption_count": 1},
    )
    cases.append(_case("roundtrip_report",
                       AnalysisReport.from_dict(
                           mini_report.to_dict()).to_dict(),
                       mini_report.to_dict()))

    # --- 渲染 ---
    cases.append(_case("render_rows_count",
                       len(render_assumption_rows(mini_report)), 1))
    cases.append(_case("render_rule_rows_count",
                       len(render_rule_hit_rows(mini_report)), 1))
    rendered = render_markdown(mini_report)
    cases.append(_case("render_contains_statement",
                       complete.statement in rendered, True))
    cases.append(_case("render_declares_origin",
                       mini_report.data_origin in rendered, True))
    cases.append(_case("render_has_acceptance",
                       spec_of(STEP_NUM).acceptance[:8] in rendered, True))
    graph_payload = render_graph_payload(dag_graph)
    cases.append(_case("render_graph_node_count",
                       graph_payload["node_count"], 4))
    cases.append(_case("impact_percentile_rows_len",
                       len(impact_percentile_rows(mini_report)), 5))
    return cases


# ---------------------------------------------------------------------------
# 12. 步骤实现
# ---------------------------------------------------------------------------


class Step023(Step):
    """023 implicit_assumptions：隐含假设识别、来源逐字校验与影响分析。

    程序产出的是带「待核」降级与可解释规则的结构化清单，不代替研究者
    判定假设是否成立、不代替人工判读与主问题相关性。
    """

    SPEC_NUM = 23  # 与 steps_data.py 的 num=23 对应（审计按字面量校验）
    requires_human = False
    description = ("识别隐含前提并分析影响：规则引擎、来源逐字校验、依赖图、"
                   "可检验性/影响分级、矛盾对与待核降级；结论保留人工判读")

    def __init__(self, ctx: Any) -> None:
        super().__init__(ctx)
        self.report: AnalysisReport | None = None
        self.selftest_results: list[dict[str, Any]] = []
        self.written: list[Any] = []

    def _load(self) -> None:
        """装载并分析：全部真实计算集中在 load_payload()。"""
        self.report = load_payload(self.ctx)

    def _write(self) -> list[Any]:
        """写主产物 + 结构化 JSON/CSV/图/矛盾/自测/核验记录。"""
        assert self.report is not None
        store = self.store
        report = self.report
        self.selftest_results = self_test()
        written: list[Any] = []

        written.append(store.write_json(ARTIFACT_JSON, report.to_dict()))
        written.append(store.write_csv(
            ARTIFACT_CSV, render_assumption_rows(report),
            fieldnames=[
                "aid", "statement", "accepted_by", "evidence_never_tested",
                "related_to_main", "category", "explicitness", "testability",
                "impact", "status", "polarity", "subject", "doc_id", "page",
                "paragraph", "quote_verified", "located_offset",
                "rule_hit_count", "downstream_count", "impact_score",
                "testability_score", "pending_reason",
            ]))
        written.append(store.write_csv(
            ARTIFACT_RULES_CSV, render_rule_hit_rows(report),
            fieldnames=[
                "aid", "rule_id", "direction", "category_hint", "trigger",
                "matched", "span_start", "span_end", "weight", "explanation",
            ]))
        written.append(store.write_json(
            ARTIFACT_GRAPH, render_graph_payload(report.graph)))
        written.append(store.write_json(
            ARTIFACT_CONTRADICTIONS,
            render_contradiction_payload(report)))
        written.append(store.write_json(ARTIFACT_SELFTEST, {
            "total": len(self.selftest_results),
            "passed": sum(1 for c in self.selftest_results if c["passed"]),
            "cases": self.selftest_results,
        }))
        written.append(store.write_json(
            ARTIFACT_VERIFICATION,
            render_verification_payload(report, self.ctx.data_origins)))

        # 主产物：报告不渲染验收断言的动态通过状态，避免自引用；
        # acceptance() 直接基于已落盘的产物内容重算断言。
        report_text = render_markdown(report)
        written.append(store.write_text(ARTIFACT_MD, report_text))
        return written

    def run(self) -> StepResult:
        self.ctx.event("load_inputs", inputs=[INPUT_NAME])
        self._load()
        assert self.report is not None
        self.written = self._write()
        metrics = dict(self.report.metrics)
        metrics["self_test_passed"] = sum(
            1 for c in self.selftest_results if c["passed"])
        metrics["self_test_total"] = len(self.selftest_results)
        metrics["data_origin"] = self.report.data_origin
        return self.ctx.result(
            artifacts=self.written,
            metrics=metrics,
            note=("隐含假设清单与影响分析完成；假设、引句、依赖边均来自输入材料，"
                  "程序只做识别、逐字校验、分级与验收，不代写研究内容、"
                  "不臆断证据不足的条目"),
        )

    def _checks(self, report_text: str | None = None) -> list[Check]:
        """把 023 验收标准逐条转成基于产物内容的真实断言（≥10 条）。"""
        report = self.report
        checks: list[Check] = []
        if report is None:
            return [Check("report_loaded", False, "分析结果未装载")]
        if report_text is None:
            try:
                report_text = self.store.read_text(ARTIFACT_MD)
            except (FileNotFoundError, OSError):
                report_text = ""
        json_path = self.store.resolve(ARTIFACT_JSON)
        items = io.read_json(json_path).get("assumptions", []) \
            if json_path.is_file() else []
        graph_path = self.store.resolve(ARTIFACT_GRAPH)
        graph = io.read_json(graph_path) if graph_path.is_file() else {}
        contra_path = self.store.resolve(ARTIFACT_CONTRADICTIONS)
        contra = io.read_json(contra_path) if contra_path.is_file() else {}
        ids = {a["aid"] for a in items}

        checks.append(Check(
            "main_artifact_exists_and_nonempty",
            len(report_text) > 400,
            f"主产物字节长度 {len(report_text)}（阈值 400）", ARTIFACT_MD))
        checks.append(Check(
            "each_assumption_names_accepter",
            bool(items) and all(_as_str(a.get("accepted_by")).strip()
                                for a in items),
            "每条假设注明「谁默认接受」", ARTIFACT_JSON))
        checks.append(Check(
            "each_assumption_has_untested_evidence",
            bool(items) and all(_as_str(a.get("evidence_never_tested")).strip()
                                for a in items),
            "每条假设注明「从未被检验的证据」", ARTIFACT_JSON))
        checks.append(Check(
            "each_assumption_related_to_main",
            bool(items) and all(a.get("related_to_main") is True
                                for a in items),
            "每条假设与主问题相关（来自录入字段）", ARTIFACT_JSON))
        checks.append(Check(
            "all_categories_in_taxonomy",
            bool(items) and all(a.get("category") in CATEGORIES
                                for a in items),
            "全部类别属于分类体系", ARTIFACT_JSON))
        checks.append(Check(
            "all_explicitness_classified",
            bool(items) and all(a.get("explicitness") in EXPLICITNESS_LEVELS
                                for a in items),
            "显式/隐含区分已逐条标注", ARTIFACT_JSON))
        checks.append(Check(
            "all_testability_graded",
            bool(items) and all(a.get("testability") in TESTABILITY_LEVELS
                                for a in items),
            "可检验性已逐条分级", ARTIFACT_JSON))
        checks.append(Check(
            "all_impact_assessed",
            bool(items) and all(a.get("impact") in IMPACT_LEVELS
                                for a in items),
            "影响范围已逐条评估", ARTIFACT_JSON))
        checks.append(Check(
            "pending_items_have_reason",
            all(_as_str(a.get("pending_reason")).strip()
                for a in items if a.get("status") == PENDING_STATUS),
            f"待核条目 {sum(1 for a in items if a.get('status') == PENDING_STATUS)} "
            "条，均写明理由（证据不足标待核而非臆断）", ARTIFACT_JSON))
        checks.append(Check(
            "verbatim_binding_recorded",
            bool(items) and all(
                "quote_verified" in _as_dict(a.get("source"))
                for a in items),
            "每条假设绑定来源定位并含逐字校验标记", ARTIFACT_JSON))
        checks.append(Check(
            "verbatim_binding_self_consistent",
            all(a.get("status") != PENDING_STATUS
                or not _as_dict(a.get("source")).get("quote_verified")
                for a in items),
            "标待核的假设不含有逐字命中的来源（状态自洽）", ARTIFACT_JSON))
        checks.append(Check(
            "dependency_graph_acyclic",
            graph.get("has_cycle") is False,
            "假设-论断依赖有向图无环（DFS 三色标记）", ARTIFACT_GRAPH))
        checks.append(Check(
            "topological_order_covers_nodes",
            bool(graph.get("topological_order"))
            and len(graph["topological_order"]) == graph.get("node_count"),
            f"拓扑序覆盖 {len(graph.get('topological_order', []))}"
            f"/{graph.get('node_count')} 个节点", ARTIFACT_GRAPH))
        recomputed = detect_contradictions(report.assumptions, report.config)
        recorded_pairs = _as_list(contra.get("pairs"))
        checks.append(Check(
            "contradiction_pairs_consistent",
            len(recorded_pairs) == len(recomputed)
            and all(p.get("a_aid") in ids and p.get("b_aid") in ids
                    for p in recorded_pairs),
            f"矛盾对 {len(recorded_pairs)} 组，重算 {len(recomputed)} 组一致",
            ARTIFACT_CONTRADICTIONS))
        csv_path = self.store.resolve(ARTIFACT_CSV)
        csv_rows = io.read_csv(csv_path) if csv_path.is_file() else []
        checks.append(Check(
            "csv_row_count_matches",
            bool(items) and len(csv_rows) == len(items),
            f"CSV 行数 {len(csv_rows)} == 假设数 {len(items)}", ARTIFACT_CSV))
        checks.append(Check(
            "structured_json_roundtrip",
            bool(items) and all(
                Assumption.from_dict(a).to_dict() == a for a in items),
            "结构化 JSON 中假设记录可无损往返", ARTIFACT_JSON))
        st_path = self.store.resolve(ARTIFACT_SELFTEST)
        st = io.read_json(st_path) if st_path.is_file() else {}
        checks.append(Check(
            "module_self_test_all_passed",
            st.get("total", 0) >= 40
            and st.get("passed") == st.get("total"),
            f"内嵌自测 {st.get('passed')}/{st.get('total')} 通过",
            ARTIFACT_SELFTEST))
        checks.append(Check(
            "report_contains_all_statements",
            bool(report_text) and all(
                a.get("statement") in report_text for a in items),
            "主产物逐条包含假设陈述", ARTIFACT_MD))
        checks.append(Check(
            "report_declares_data_origin",
            bool(report_text) and report.data_origin in report_text,
            f"主产物声明数据来源 {report.data_origin}", ARTIFACT_MD))
        rules_path = self.store.resolve(ARTIFACT_RULES_CSV)
        rule_rows = io.read_csv(rules_path) if rules_path.is_file() else []
        checks.append(Check(
            "rule_hits_are_explainable",
            bool(rule_rows) and all(
                _as_str(r.get("explanation")).strip()
                and _as_str(r.get("rule_id")).strip()
                for r in rule_rows),
            f"触发词命中 {len(rule_rows)} 条，均带规则 id 与解释",
            ARTIFACT_RULES_CSV))
        return checks

    def acceptance(self, result: StepResult) -> list[Check]:
        return self._checks()


STEP_CLASS = Step023


# ---------------------------------------------------------------------------
# 13. 独立 CLI：本文件可单独运行自检
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="步骤 023 implicit_assumptions：隐含假设识别与影响分析")
    parser.add_argument("--self-test", dest="self_test", action="store_true",
                        help="运行本模块内置的确定性自测（不依赖外部文件）")
    parser.add_argument("--selftest", dest="selftest", action="store_true",
                        help="用 selftest_inputs 的合成材料执行整步")
    parser.add_argument("--list-tests", dest="list_tests", action="store_true",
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
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2,
                         default=str))
        return 0 if result.passed else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
